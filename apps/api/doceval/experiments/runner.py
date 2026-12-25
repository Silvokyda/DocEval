"""Experiment runner: the same frozen cases and documents against every configuration.

State lives in PostgreSQL. A run that was cancelled, interrupted or stopped by a limit continues from
the results already stored.
"""

import platform
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..documents.service import ensure_index
from ..evaluations.datasets import CASE_FIELDS, get_dataset
from ..evaluations.judge import judge_answer
from ..evaluations.metrics import (
    aggregate,
    answer_metrics,
    citation_metrics,
    classify_failure,
    evidence_needs,
    retrieval_metrics,
)
from ..generation.service import PROMPTS, answer_question
from ..models import Document, Experiment, ExperimentConfig, Result, now
from ..observability import log
from ..providers.llm import validate_model
from ..providers.local_models import ProviderError
from ..retrieval.service import RetrievalConfig, retrieve
from ..usage import BudgetExceeded, is_free

MAX_ATTEMPTS = 2
RESUMABLE = {"completed_with_errors", "cancelled", "limit_reached", "failed", "interrupted"}


class ExperimentError(ValueError):
    pass


class RunConfig(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    retrieval: RetrievalConfig = RetrievalConfig()
    # "none" evaluates retrieval only.
    generation_model: str = "local:extractive"
    prompt_version: str = "v2-strict"
    judge_model: str | None = None
    use_cache: bool = True


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dataset_id: uuid.UUID
    configs: list[RunConfig] = Field(min_length=1, max_length=12)
    # Leaves out cases nobody has checked in any way.
    skip_unreviewed: bool = False
    concurrency: int = Field(1, ge=1)
    max_tokens: int = Field(500_000, ge=1)
    max_cost_usd: float = Field(0.5, ge=0)


def create_experiment(session: Session, data: ExperimentIn) -> Experiment:
    ceiling = get_settings()
    if data.concurrency > ceiling.max_experiment_concurrency:
        raise ExperimentError(f"Concurrency cannot exceed {ceiling.max_experiment_concurrency}.")
    if data.max_tokens > ceiling.max_experiment_tokens:
        raise ExperimentError(f"The token limit cannot exceed {ceiling.max_experiment_tokens}.")
    if data.max_cost_usd > ceiling.max_experiment_cost_usd:
        raise ExperimentError(f"The cost limit cannot exceed ${ceiling.max_experiment_cost_usd:.2f}.")
    labels = [c.label for c in data.configs]
    if len(set(labels)) != len(labels):
        raise ExperimentError("Each configuration needs a different label.")
    for config in data.configs:
        validate_model(config.generation_model)
        if config.judge_model:
            validate_model(config.judge_model)
            if config.judge_model in {"none", "local:extractive"}:
                raise ExperimentError("The judge must be a chat model.")
        if config.prompt_version not in PROMPTS:
            raise ExperimentError(f"Unknown prompt version: {config.prompt_version}")

    dataset = get_dataset(session, data.dataset_id)
    cases = [
        {**{f: getattr(c, f) for f in CASE_FIELDS}, "review_status": c.review_status}
        for c in dataset.cases
        if not (data.skip_unreviewed and c.review_status == "unreviewed")
    ]
    if not cases:
        raise ExperimentError("The dataset has no cases to run.")
    documents = list(session.scalars(select(Document).where(Document.status == "ready")))
    available = {d.filename for d in documents}
    missing = {s["document"] for c in cases for s in c["expected_sources"]} - available
    if missing:
        raise ExperimentError(f"These documents are not ready: {', '.join(sorted(missing))}")

    experiment = Experiment(
        name=data.name,
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        dataset_version=dataset.version,
        cases=cases,
        documents=[
            {
                "id": str(d.id),
                "filename": d.filename,
                "title": d.title,
                "version": d.version,
                "checksum": d.checksum,
                "source_url": d.source_url,
                "page_count": d.page_count,
            }
            for d in documents
        ],
        limits={
            "concurrency": data.concurrency,
            "max_tokens": data.max_tokens,
            "max_cost_usd": data.max_cost_usd,
        },
        environment={
            "doceval": "0.1.0",
            "python": platform.python_version(),
            "platform": platform.platform(),
            "fastembed": version("fastembed"),
            "onnxruntime": version("onnxruntime"),
        },
        total_count=len(cases) * len(data.configs),
        configs=[
            ExperimentConfig(position=i, label=c.label, config=c.model_dump(exclude={"label"}))
            for i, c in enumerate(data.configs)
        ],
    )
    session.add(experiment)
    session.flush()
    return experiment


def evaluate_case(case: dict[str, Any], config: RunConfig, document_ids: list[uuid.UUID]) -> dict[str, Any]:
    """Run one question through one configuration and score it."""
    row: dict[str, Any] = {"retrieval": {}, "answer": {}, "scores": {}, "error": None, "failure": None}
    needs = evidence_needs(case["expected_sources"])
    try:
        with session_scope() as session:
            retrieved = retrieve(session, case["question"], config.retrieval, document_ids)
        row["retrieval"] = retrieved.model_dump()
        pages = [(h.document, h.page_number) for h in retrieved.hits]
        scores: dict[str, Any] = retrieval_metrics(pages, needs, config.retrieval.top_k)
        answer: dict[str, Any] | None = None
        if config.generation_model != "none":
            answer = answer_question(
                case["question"],
                retrieved.hits,
                config.generation_model,
                config.prompt_version,
                config.use_cache,
            ).model_dump()
            row["answer"] = answer
            scores |= answer_metrics(case, answer["answer"], not answer["sufficient_evidence"])
            scores |= citation_metrics(
                [(c["document"], c["page_number"]) for c in answer["citations"]],
                len(answer["invalid_citations"]),
                needs,
                [c["quote_verified"] for c in answer["citations"]],
                answer["answer"],
                [c["evidence"] for c in answer["citations"]],
                case["question"],
            )
            if config.judge_model and case["answerable"] and answer["sufficient_evidence"]:
                try:
                    scores["judge"] = judge_answer(case, answer, config.judge_model)
                except (ProviderError, ValueError) as exc:
                    scores["judge_error"] = str(exc)
        row["scores"] = scores
        row["failure"] = classify_failure(case, scores, answer, None)
    except (ProviderError, ValueError) as exc:
        row["error"] = str(exc)[:500]
        row["failure"] = "provider_error"
    return row


def _usage(row: dict[str, Any]) -> tuple[int, float]:
    answer, judge = row["answer"], row["scores"].get("judge") or {}
    tokens = int(judge.get("tokens", 0))
    cost = float(judge.get("cost_usd", 0.0))
    if answer and not answer["cached"]:
        tokens += answer["input_tokens"] + answer["output_tokens"]
        cost += answer["cost_usd"]
    return tokens, cost


def run_experiment(experiment_id: uuid.UUID) -> None:
    with session_scope() as session:
        experiment = session.get(Experiment, experiment_id)
        if experiment is None or experiment.status == "running":
            return
        experiment.status, experiment.error = "running", None
        experiment.started_at = experiment.started_at or now()
        experiment.finished_at = None
        cases, limits = experiment.cases, experiment.limits
        document_ids = [uuid.UUID(d["id"]) for d in experiment.documents]
        versions = {uuid.UUID(d["id"]): d["version"] for d in experiment.documents}
        configs = [(c.id, RunConfig(label=c.label, **c.config)) for c in experiment.configs]
        done = {
            (r.config_id, r.case_key): {"answer": r.answer, "scores": r.scores}
            for r in session.scalars(select(Result).filter_by(experiment_id=experiment_id))
        }
        current = {
            i: v
            for i, v in session.execute(
                select(Document.id, Document.version).where(Document.status == "ready")
            )
        }
    log("experiment_started", experiment_id=experiment_id, resumed_results=len(done))
    if any(current.get(i) != v for i, v in versions.items()):
        _finish(
            experiment_id, "failed", "Documents changed after this experiment was created. Create a new one."
        )
        return

    used = [_usage(r) for r in done.values()]
    totals = {"tokens": sum(t for t, _ in used), "cost": sum(c for _, c in used)}
    lock = threading.Lock()
    stop: dict[str, str] = {}

    def should_stop(config: RunConfig) -> bool:
        if stop:
            return True
        with session_scope() as session:
            if session.scalar(select(Experiment.cancel_requested).where(Experiment.id == experiment_id)):
                stop.setdefault("cancelled", "Cancelled.")
        paid = not is_free(config.generation_model) or config.judge_model
        if paid and totals["tokens"] >= limits["max_tokens"]:
            stop.setdefault("limit_reached", "The token limit for this experiment was reached.")
        if paid and totals["cost"] >= limits["max_cost_usd"]:
            stop.setdefault("limit_reached", "The cost limit for this experiment was reached.")
        return bool(stop)

    def work(config_id: uuid.UUID, config: RunConfig, case: dict[str, Any]) -> None:
        if should_stop(config):
            return
        attempt = 0
        try:
            while attempt < MAX_ATTEMPTS:
                attempt += 1
                row = evaluate_case(case, config, document_ids)
                if not row["error"]:
                    break
        except BudgetExceeded as exc:
            stop.setdefault("limit_reached", str(exc))
            return
        except Exception as exc:  # A bug in one case must not lose the rest of the run.
            log("case_failed", experiment_id=experiment_id, case=case["key"], exception=type(exc).__name__)
            row = {"retrieval": {}, "answer": {}, "scores": {}, "failure": "provider_error"}
            row["error"] = f"Unexpected {type(exc).__name__}."
        tokens, cost = _usage(row)
        with lock:
            totals["tokens"] += tokens
            totals["cost"] += cost
        with session_scope() as session:
            session.add(
                Result(
                    experiment_id=experiment_id,
                    config_id=config_id,
                    case_key=case["key"],
                    attempts=attempt,
                    **row,
                )
            )
        # Counted after the commit and one at a time, so parallel workers cannot miss each other's rows.
        with lock, session_scope() as session:
            _update_progress(session, experiment_id)

    try:
        for config_id, config in configs:
            todo = [c for c in cases if (config_id, c["key"]) not in done]
            if not todo or should_stop(config):
                continue
            r = config.retrieval
            ensure_index(document_ids, r.chunk_size, r.chunk_overlap, r.embedding_model)
            # One discarded query loads the local models, so their start-up is not counted as latency.
            with session_scope() as session:
                hits = retrieve(session, "warm up", r, document_ids).hits
            if config.generation_model == "local:extractive" and hits:
                answer_question("warm up", hits[:1], config.generation_model, config.prompt_version)
            with ThreadPoolExecutor(limits["concurrency"]) as pool:
                for future in [pool.submit(work, config_id, config, case) for case in todo]:
                    future.result()
            refresh_metrics(experiment_id)
    except Exception as exc:
        log("experiment_failed", experiment_id=experiment_id, exception=type(exc).__name__)
        safe = isinstance(exc, ProviderError | BudgetExceeded)
        _finish(experiment_id, "failed", str(exc) if safe else f"Unexpected {type(exc).__name__}.")
        return

    refresh_metrics(experiment_id)
    if stop:
        status, message = next(iter(stop.items()))
        _finish(experiment_id, status, message)
        return
    with session_scope() as session:
        errors = session.scalar(
            select(func.count()).where(Result.experiment_id == experiment_id, Result.error.is_not(None))
        )
    _finish(experiment_id, "completed_with_errors" if errors else "completed", None)


def _update_progress(session: Session, experiment_id: uuid.UUID) -> None:
    count = select(func.count()).select_from(Result).where(Result.experiment_id == experiment_id)
    session.execute(
        Experiment.__table__.update()  # type: ignore[attr-defined]
        .where(Experiment.__table__.c.id == experiment_id)
        .values(completed_count=count.scalar_subquery())
    )


def _finish(experiment_id: uuid.UUID, status: str, error: str | None) -> None:
    with session_scope() as session:
        experiment = session.get(Experiment, experiment_id)
        if experiment:
            experiment.status, experiment.error, experiment.finished_at = status, error, now()
    log("experiment_finished", experiment_id=experiment_id, status=status)


def result_rows(session: Session, experiment: Experiment, config_id: uuid.UUID) -> list[dict[str, Any]]:
    categories = {c["key"]: c["category"] for c in experiment.cases}
    fields = ("case_key", "error", "retrieval", "answer", "scores", "failure", "failure_override")
    return [
        {**{f: getattr(r, f) for f in fields}, "category": categories[r.case_key]}
        for r in session.scalars(select(Result).filter_by(config_id=config_id).order_by(Result.case_key))
    ]


def refresh_metrics(experiment_id: uuid.UUID) -> None:
    with session_scope() as session:
        experiment = session.get(Experiment, experiment_id)
        if experiment is None:
            return
        for config in experiment.configs:
            rows = result_rows(session, experiment, config.id)
            config.metrics = aggregate(rows) if rows else {}


def prepare_retry(session: Session, experiment: Experiment) -> None:
    """Drop failed results so the next run redoes them together with anything missing."""
    if experiment.status not in RESUMABLE:
        raise ExperimentError("Only a stopped experiment or one with errors can be retried.")
    session.execute(delete(Result).where(Result.experiment_id == experiment.id, Result.error.is_not(None)))
    _update_progress(session, experiment.id)
    experiment.cancel_requested = False
    experiment.status, experiment.error = "queued", None
    session.flush()


def mark_interrupted() -> None:
    """After a restart nothing is running any more, whatever the database says."""
    with session_scope() as session:
        for experiment in session.scalars(
            select(Experiment).where(Experiment.status.in_(["running", "queued"]))
        ):
            experiment.status = "interrupted"
            experiment.error = "The server restarted during this run. Retry to continue it."
