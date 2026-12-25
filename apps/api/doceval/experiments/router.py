import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import session_scope
from ..evaluations.metrics import FAILURES
from ..jobs import enqueue_experiment
from ..models import Experiment, ExperimentConfig, Result, now
from ..security import require_admin
from .report import comparisons, experiment_summary, full_report, markdown_report
from .runner import ExperimentIn, create_experiment, prepare_retry, refresh_metrics

router = APIRouter(tags=["experiments"])
admin = [Depends(require_admin)]


def _get(session: Session, experiment_id: uuid.UUID) -> Experiment:
    experiment = session.get(Experiment, experiment_id)
    if experiment is None:
        raise HTTPException(404, "Experiment not found.")
    return experiment


@router.get("/experiments")
def index() -> list[dict[str, Any]]:
    with session_scope() as session:
        query = select(Experiment).order_by(Experiment.created_at.desc()).limit(200)
        return [experiment_summary(e) for e in session.scalars(query)]


@router.post("/experiments", status_code=202, dependencies=admin)
def create(data: ExperimentIn) -> dict[str, Any]:
    with session_scope() as session:
        experiment = create_experiment(session, data)
        result = experiment_summary(experiment)
    enqueue_experiment(experiment.id)
    return result


@router.get("/experiments/{experiment_id}")
def detail(experiment_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        return experiment_summary(experiment) | {
            "documents": experiment.documents,
            "environment": experiment.environment,
            "comparisons": comparisons(session, experiment),
        }


@router.post("/experiments/{experiment_id}/cancel", dependencies=admin)
def cancel(experiment_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        if experiment.status not in ("queued", "running"):
            raise HTTPException(409, "This experiment is not running.")
        experiment.cancel_requested = True
        session.flush()
        return experiment_summary(experiment)


@router.post("/experiments/{experiment_id}/retry", status_code=202, dependencies=admin)
def retry(experiment_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        prepare_retry(session, experiment)
        result = experiment_summary(experiment)
    enqueue_experiment(experiment_id)
    return result


@router.delete("/experiments/{experiment_id}", status_code=204, dependencies=admin)
def delete(experiment_id: uuid.UUID) -> Response:
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        if experiment.status in ("queued", "running"):
            raise HTTPException(409, "Cancel the experiment before deleting it.")
        session.delete(experiment)
    return Response(status_code=204)


@router.get("/experiments/{experiment_id}/report")
def report(experiment_id: uuid.UUID, format: Literal["json", "md"] = "json") -> Response:
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        if format == "md":
            content, media = markdown_report(session, experiment), "text/markdown"
        else:
            content = json.dumps(full_report(session, experiment), indent=2, ensure_ascii=False)
            media = "application/json"
    name = f"experiment-{experiment_id}.{format}"
    return Response(
        content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


def _result_dict(result: Result, label: str, case: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(result.id),
        "experiment_id": str(result.experiment_id),
        "config_id": str(result.config_id),
        "config_label": label,
        "case": case,
        "error": result.error,
        "attempts": result.attempts,
        "retrieval": result.retrieval,
        "answer": result.answer,
        "scores": result.scores,
        "failure": result.failure,
        "failure_override": result.failure_override,
        "review_notes": result.review_notes,
        "reviewed_by": result.reviewed_by,
        "reviewed_at": result.reviewed_at.isoformat() if result.reviewed_at else None,
    }


@router.get("/experiments/{experiment_id}/results")
def results(experiment_id: uuid.UUID) -> list[dict[str, Any]]:
    """One compact row per question and configuration, for the failure explorer list."""
    with session_scope() as session:
        experiment = _get(session, experiment_id)
        cases = {c["key"]: c for c in experiment.cases}
        rows = session.execute(
            select(Result, ExperimentConfig.label)
            .join(ExperimentConfig)
            .where(Result.experiment_id == experiment_id)
            .order_by(ExperimentConfig.position, Result.case_key)
        )
        return [
            {
                "id": str(r.id),
                "config_id": str(r.config_id),
                "config_label": label,
                "case_key": r.case_key,
                "question": cases[r.case_key]["question"],
                "category": cases[r.case_key]["category"],
                "answer_correct": r.scores.get("answer_correct"),
                "recall_at_k": r.scores.get("recall_at_k"),
                "citation_precision": r.scores.get("citation_precision"),
                "failure": r.failure_override or r.failure,
                "overridden": r.failure_override is not None,
                "reviewed": r.reviewed_at is not None,
            }
            for r, label in rows
        ]


@router.get("/results/{result_id}")
def result_detail(result_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        result = session.get(Result, result_id)
        if result is None:
            raise HTTPException(404, "Result not found.")
        experiment = session.get_one(Experiment, result.experiment_id)
        config = session.get_one(ExperimentConfig, result.config_id)
        case = next(c for c in experiment.cases if c["key"] == result.case_key)
        return _result_dict(result, config.label, case) | {
            "documents": {d["filename"]: d["id"] for d in experiment.documents}
        }


class ReviewIn(BaseModel):
    # None keeps the automatic classification; "none" marks the result as not a failure.
    failure_override: str | None = None
    notes: str = Field("", max_length=5000)
    reviewer: str = Field(min_length=1, max_length=200)


@router.put("/results/{result_id}/review", dependencies=admin)
def review_result(result_id: uuid.UUID, data: ReviewIn) -> dict[str, Any]:
    if data.failure_override not in {None, "none", *FAILURES}:
        raise HTTPException(422, "Unknown failure category.")
    with session_scope() as session:
        result = session.get(Result, result_id)
        if result is None:
            raise HTTPException(404, "Result not found.")
        result.failure_override = data.failure_override
        result.review_notes = data.notes
        result.reviewed_by = data.reviewer
        result.reviewed_at = now()
        experiment_id = result.experiment_id
    refresh_metrics(experiment_id)
    return result_detail(result_id)
