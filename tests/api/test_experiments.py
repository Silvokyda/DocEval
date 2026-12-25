import json

import pytest

from doceval.db import session_scope
from doceval.documents.service import process_document
from doceval.evaluations.datasets import (
    DatasetError,
    check_sources,
    create_dataset,
    duplicate_dataset,
    export_dataset,
    get_dataset,
    import_cases,
    parse_cases,
    review_case,
)
from doceval.experiments.report import full_report, markdown_report, paired_difference
from doceval.experiments.runner import (
    ExperimentError,
    ExperimentIn,
    RunConfig,
    create_experiment,
    mark_interrupted,
    prepare_retry,
    refresh_metrics,
    run_experiment,
)
from doceval.models import Experiment, Result
from doceval.providers.llm import TEST_MODELS
from doceval.providers.local_models import ProviderError

PAGES = ["The Aral bridge opened in 1932.", "The Aral bridge is 1149 metres long."]


def case(key, question, answer, page, evidence, **kwargs):
    source = {"document": "doc.pdf", "pages": [page], "evidence": evidence}
    return {
        "key": key,
        "question": question,
        "expected_answer": answer,
        "expected_sources": [source],
        **kwargs,
    }


CASES = [
    case("open", "When did the Aral bridge open?", "1932", 1, "opened in 1932", answer_type="numeric"),
    case("length", "How long is the Aral bridge?", "1149", 2, "is 1149 metres long", answer_type="numeric"),
    {"key": "who", "question": "Who designed the bridge?", "answerable": False, "category": "unanswerable"},
]


@pytest.fixture
def dataset(add_document):
    add_document(PAGES)
    with session_scope() as session:
        created = create_dataset(session, "Bridge")
        import_cases(session, created, parse_cases(json.dumps(CASES), "json"))
        return created.id


def oracle(system, user):
    """Answers from the source that holds the fact, and abstains otherwise."""
    question = user.rsplit("Question: ", 1)[1]
    wanted = {"When": "1932", "How ": "1149"}.get(question[:4])
    for block in user.split("<source-")[1:]:
        if wanted and wanted in block:
            label = block.split('id="')[1].split('"')[0]
            return json.dumps(
                {
                    "sufficient_evidence": True,
                    "answer": wanted,
                    "citations": [{"source": label, "quote": wanted}],
                }
            )
    return json.dumps({"sufficient_evidence": False})


@pytest.fixture
def run(dataset, config):
    TEST_MODELS["oracle"] = oracle

    def go(configs=None, execute=True, **kwargs):
        configs = configs or [
            RunConfig(label=s, retrieval=config(s, top_k=2), generation_model="test:oracle")
            for s in ("keyword", "semantic", "hybrid")
        ]
        with session_scope() as session:
            data = ExperimentIn(name="exp", dataset_id=dataset, configs=configs, **kwargs)
            experiment_id = create_experiment(session, data).id
        if execute:
            run_experiment(experiment_id)
        return experiment_id

    return go


def load(experiment_id):
    with session_scope() as session:
        experiment = session.get_one(Experiment, experiment_id)
        _ = experiment.configs
        return experiment


def test_experiment_runs_every_case_against_every_configuration(run):
    experiment = load(run(concurrency=3))
    assert (experiment.status, experiment.completed_count, experiment.total_count) == ("completed", 9, 9)
    for config in experiment.configs:
        scores = config.metrics["deterministic"]
        assert scores["answer_correct"] == {"mean": 1.0, "n": 3}
        assert scores["recall_at_k"] == {"mean": 1.0, "n": 2}
        assert scores["citation_precision"] == {"mean": 1.0, "n": 2}
        assert config.metrics["failures"] == {}
    assert experiment.dataset_version == 2 and experiment.documents[0]["version"] == 1
    assert experiment.started_at and experiment.finished_at


def test_retrieval_only_runs_need_no_model(run, config):
    experiment = load(run([RunConfig(label="r", retrieval=config("keyword"), generation_model="none")]))
    metrics = experiment.configs[0].metrics
    assert metrics["deterministic"]["answer_correct"]["n"] == 0
    assert metrics["deterministic"]["recall_at_k"]["mean"] == 1.0


def test_provider_errors_are_recorded_and_can_be_retried(run, config):
    calls = []

    def flaky(system, user):
        calls.append(1)
        if "How long" in user:
            raise ProviderError("Model provider returned HTTP 500.")
        return oracle(system, user)

    TEST_MODELS["flaky"] = flaky
    configs = [RunConfig(label="f", retrieval=config("keyword"), generation_model="test:flaky")]
    experiment_id = run(configs)
    experiment = load(experiment_id)
    assert experiment.status == "completed_with_errors"
    assert experiment.configs[0].metrics["failures"] == {"provider_error": 1}
    assert experiment.configs[0].metrics["error_rate"] == pytest.approx(1 / 3)
    with session_scope() as session:
        failed = session.query(Result).filter_by(case_key="length").one()
        assert failed.attempts == 2 and "HTTP 500" in failed.error

    TEST_MODELS["flaky"] = lambda s, u: (calls.append(1), oracle(s, u))[1]
    calls.clear()
    with session_scope() as session:
        prepare_retry(session, session.get_one(Experiment, experiment_id))
    run_experiment(experiment_id)
    experiment = load(experiment_id)
    assert (experiment.status, experiment.completed_count, len(calls)) == ("completed", 3, 1)


def test_cancellation_keeps_results_and_can_resume(run):
    experiment_id = run(execute=False)

    def cancelling(system, user):
        with session_scope() as session:
            session.get_one(Experiment, experiment_id).cancel_requested = True
        return oracle(system, user)

    TEST_MODELS["oracle"] = cancelling
    run_experiment(experiment_id)
    experiment = load(experiment_id)
    assert (experiment.status, experiment.completed_count) == ("cancelled", 1)
    TEST_MODELS["oracle"] = oracle
    with session_scope() as session:
        prepare_retry(session, session.get_one(Experiment, experiment_id))
    run_experiment(experiment_id)
    assert load(experiment_id).status == "completed"


def test_token_limit_stops_a_paid_run(run, monkeypatch):
    monkeypatch.setattr("doceval.experiments.runner.is_free", lambda model: False)
    experiment = load(run(max_tokens=1))
    assert (experiment.status, experiment.completed_count) == ("limit_reached", 1)
    assert "token limit" in experiment.error


def test_changed_documents_block_a_run(run, dataset):
    experiment_id = run(execute=False)
    with session_scope() as session:
        document_id = session.get_one(Experiment, experiment_id).documents[0]["id"]
    process_document(document_id)
    run_experiment(experiment_id)
    assert load(experiment_id).status == "failed"


def test_restart_marks_unfinished_runs(run):
    experiment_id = run(execute=False)
    mark_interrupted()
    assert load(experiment_id).status == "interrupted"


def test_invalid_experiments_are_rejected(run, config):
    good = RunConfig(label="a", retrieval=config("keyword"), generation_model="none")
    for kwargs in (
        {"configs": [good, good]},
        {"configs": [good], "max_cost_usd": 1000},
        {"configs": [good], "concurrency": 100},
        {"configs": [good.model_copy(update={"prompt_version": "nope"})]},
    ):
        with pytest.raises(ExperimentError):
            run(**kwargs)
    with pytest.raises(ProviderError):
        run([good.model_copy(update={"generation_model": "openai:gpt-4o-mini"})])


def test_judge_scores_are_kept_apart(run, config):
    TEST_MODELS["judge"] = lambda s, u: '{"correctness": 1, "groundedness": 2, "reason": "ok"}'
    configs = [
        RunConfig(
            label="j", retrieval=config("keyword"), generation_model="test:oracle", judge_model="test:judge"
        )
    ]
    metrics = load(run(configs)).configs[0].metrics
    assert metrics["judged"]["correctness"] == {"mean": 0.5, "n": 2}
    assert "correctness" not in metrics["deterministic"]


def test_reports_and_review_override(run):
    experiment_id = run()
    with session_scope() as session:
        experiment = session.get_one(Experiment, experiment_id)
        report = full_report(session, experiment)
        assert len(report["configs"]) == 3 and len(report["configs"][0]["results"]) == 3
        assert json.loads(json.dumps(report)) == report
        text = markdown_report(session, experiment)
        assert "| Recall@K | 100.0% (n=2) |" in text and "Paired comparison with keyword" in text
        result = session.query(Result).first()
        result.failure_override = "incorrect_answer"
        config_id = result.config_id
    refresh_metrics(experiment_id)
    metrics = {c.id: c.metrics for c in load(experiment_id).configs}
    assert metrics[config_id]["failures"] == {"incorrect_answer": 1}


def test_paired_difference():
    base = {str(i): 0.0 for i in range(20)}
    better = paired_difference(base, {k: 1.0 for k in base})
    assert better["difference"] == 1 and better["conclusive"] and better["better"] == 20
    mixed = paired_difference(base | {"0": 1.0}, base | {"1": 1.0})
    assert mixed["difference"] == 0 and not mixed["conclusive"]
    assert paired_difference({}, base) is None


# Datasets


@pytest.mark.parametrize("fmt", ["json", "csv"])
def test_export_import_round_trip(dataset, fmt):
    with session_scope() as session:
        original = get_dataset(session, dataset)
        content = export_dataset(original, fmt)
        cases = parse_cases(content, fmt)
        assert [c.key for c in cases] == ["length", "open", "who"]
        copy = create_dataset(session, "Copy")
        assert import_cases(session, copy, cases) == {"added": 3, "updated": 0}
        assert import_cases(session, copy, cases) == {"added": 0, "updated": 3}
        session.expire(copy)
        assert parse_cases(export_dataset(copy, fmt), fmt) == cases


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("nope", "not valid"),
        ("[]", "no cases"),
        ('[{"key": "a", "question": "Why is it?"}]', "expected answer"),
        ('[{"key": "a b", "question": "Why is it?", "answerable": false}]', "Case 1: key"),
        (
            '[{"key":"a","question":"Why?","answerable":false},{"key":"a","question":"Who?","answerable":false}]',
            "unique",
        ),
        ("[3]", "Case 1"),
    ],
)
def test_bad_imports_are_rejected(content, message):
    with pytest.raises(DatasetError, match=message):
        parse_cases(content, "json")


def test_review_states(dataset):
    with session_scope() as session:
        ds = get_dataset(session, dataset)
        assert {c.review_status for c in ds.cases} == {"unreviewed"}
        report = {r["key"]: r for r in check_sources(session, ds)}
        assert report["open"]["checked"] and not report["who"]["checked"]
        by_key = {c.key: c for c in ds.cases}
        # A verified quote is not a human review, and an unanswerable case has no quote to verify.
        assert by_key["open"].review_status == "source_checked"
        assert by_key["who"].review_status == "unreviewed"
        with pytest.raises(DatasetError):
            review_case(session, by_key["who"], " ", True)
        review_case(session, by_key["who"], "Sam", True)
        assert by_key["who"].review_status == "human_reviewed"
        # Editing the question withdraws the review.
        changed = parse_cases(json.dumps([CASES[2] | {"question": "Who built the bridge?"}]), "json")
        import_cases(session, ds, changed)
        assert by_key["who"].review_status == "unreviewed"


def test_source_check_finds_wrong_quotes(dataset):
    with session_scope() as session:
        ds = get_dataset(session, dataset)
        bad = case("bad", "When did it close?", "1999", 1, "closed in 1999")
        import_cases(session, ds, parse_cases(json.dumps([bad]), "json"))
        session.expire(ds)
        report = {r["key"]: r for r in check_sources(session, ds)}
        assert "quote not found" in report["bad"]["problems"][0]


def test_read_only_datasets_can_be_duplicated_but_not_edited(dataset):
    with session_scope() as session:
        ds = get_dataset(session, dataset)
        ds.read_only = True
        with pytest.raises(DatasetError, match="read-only"):
            get_dataset(session, dataset, for_edit=True)
        copy = duplicate_dataset(session, ds, "Mine")
        session.refresh(copy)
        assert not copy.read_only and len(copy.cases) == 3
