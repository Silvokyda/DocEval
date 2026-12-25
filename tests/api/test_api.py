"""REST and MCP interfaces."""

import json
import logging
import time

import anyio
import pytest
from conftest import make_pdf
from fastapi.testclient import TestClient

from doceval.config import get_settings
from doceval.main import create_app
from doceval.providers.llm import TEST_MODELS
from doceval.security import limiter

ADMIN = {"Authorization": "Bearer test-admin-key"}
PAGES = ["The Aral bridge opened in 1932.", "The Aral bridge is 1149 metres long."]
RETRIEVAL = {"strategy": "hybrid", "embedding_model": "test:hash", "reranker_model": "test:overlap"}


@pytest.fixture
def client():
    limiter.reset()
    with TestClient(create_app()) as c:
        yield c


def wait_for(check, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := check():
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


def upload(client, pages=PAGES, name="doc.pdf"):
    response = client.post("/api/documents", files={"file": (name, make_pdf(pages))}, headers=ADMIN)
    assert response.status_code == 202, response.text
    document_id = response.json()["id"]
    return wait_for(
        lambda: (
            (d := client.get(f"/api/documents/{document_id}").json())["status"] in ("ready", "failed") and d
        )
    )


def test_upload_ask_and_open_the_cited_page(client):
    document = upload(client)
    assert (document["status"], document["page_count"], document["chunk_count"]) == ("ready", 2, 2)
    TEST_MODELS["m"] = lambda s, u: json.dumps(
        {
            "sufficient_evidence": True,
            "answer": "1932",
            "citations": [{"source": "S1", "quote": "opened in 1932"}],
        }
    )
    body = {"question": "When was the bridge opened?", "retrieval": RETRIEVAL, "generation_model": "test:m"}
    answer = client.post("/api/ask", json=body).json()
    citation = answer["citations"][0]
    page = client.get(f"/api/documents/{citation['document_id']}/pages/{citation['page_number']}").json()
    assert "opened in 1932" in page["text"]
    assert answer["retrieval_ms"] > 0
    pdf = client.get(f"/api/documents/{document['id']}/file")
    assert pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["x-content-type-options"] == "nosniff"


def test_duplicate_and_invalid_uploads(client):
    upload(client)
    files = {"file": ("other.pdf", make_pdf(PAGES))}
    first = client.get("/api/documents").json()
    assert len(first) == 1
    bad = client.post("/api/documents", files={"file": ("x.pdf", b"hello")}, headers=ADMIN)
    assert bad.status_code == 422 and "PDF" in bad.json()["detail"]
    big = client.post("/api/documents", files={"file": ("x.pdf", b"0" * 3 * 1024 * 1024)}, headers=ADMIN)
    assert big.status_code == 413
    assert files  # PDF bytes embed a random id, so content duplicates are covered in test_documents.


def test_identical_bytes_conflict(client):
    content = make_pdf(PAGES)
    for expected in (202, 409):
        r = client.post("/api/documents", files={"file": ("a.pdf", content)}, headers=ADMIN)
        assert r.status_code == expected


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/documents"),
        ("delete", "/api/documents/00000000-0000-0000-0000-000000000000"),
        ("post", "/api/documents/00000000-0000-0000-0000-000000000000/reprocess"),
        ("post", "/api/datasets"),
        ("delete", "/api/datasets/00000000-0000-0000-0000-000000000000"),
        ("post", "/api/experiments"),
        ("post", "/api/experiments/00000000-0000-0000-0000-000000000000/cancel"),
        ("put", "/api/results/00000000-0000-0000-0000-000000000000/review"),
        ("put", "/api/settings"),
    ],
)
def test_changes_need_the_admin_key(client, method, path):
    kwargs = {"files": {"file": ("a.pdf", b"x")}} if path == "/api/documents" else {}
    if method in ("post", "put") and not kwargs:
        kwargs = {"json": {}}
    assert getattr(client, method)(path, **kwargs).status_code == 401
    wrong = {"Authorization": "Bearer wrong"}
    assert getattr(client, method)(path, headers=wrong, **kwargs).status_code == 401


def test_every_changing_route_is_protected():
    public = {"/api/retrieve", "/api/ask"}  # Free models only; see the next test.
    spec = create_app().openapi()
    with TestClient(create_app()) as c:
        for path, operations in spec["paths"].items():
            for method in operations:
                if method == "get" or path in public:
                    continue
                url = path
                for name in ("document_id", "dataset_id", "case_id", "experiment_id", "result_id"):
                    url = url.replace("{" + name + "}", "00000000-0000-0000-0000-000000000000")
                status = c.request(method.upper(), url).status_code
                assert status == 401, f"{method} {path} returned {status}"


def test_anonymous_users_cannot_reach_paid_models(client):
    upload(client)
    question = {"question": "How long is the bridge?"}
    paid = client.post(
        "/api/ask", json={**question, "retrieval": RETRIEVAL, "generation_model": "openai:gpt-4o-mini"}
    )
    assert paid.status_code == 401
    embedding = {**RETRIEVAL, "embedding_model": "openai:text-embedding-3-small"}
    assert client.post("/api/retrieve", json={**question, "configs": [embedding]}).status_code == 401
    # Nor can they trigger new indexing work.
    other = {**RETRIEVAL, "chunk_size": 333}
    assert client.post("/api/retrieve", json={**question, "configs": [other]}).status_code == 409
    assert (
        client.post("/api/retrieve", json={**question, "configs": [other]}, headers=ADMIN).status_code == 200
    )


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_per_minute", 3)
    codes = [client.get("/api/documents").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_cors_only_allows_configured_origins(client):
    ok = client.get("/api/documents", headers={"Origin": "http://localhost:3000"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = client.get("/api/documents", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_validation_and_not_found(client):
    assert client.post("/api/retrieve", json={"question": "x", "configs": []}).status_code == 422
    assert client.get("/api/documents/not-a-uuid").status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    for path in (
        f"documents/{missing}",
        f"datasets/{missing}",
        f"experiments/{missing}",
        f"results/{missing}",
    ):
        assert client.get(f"/api/{path}").status_code == 404


def test_production_refuses_to_start_without_an_admin_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_api_key", None)
    monkeypatch.setattr(get_settings(), "doceval_env", "production")
    with pytest.raises(RuntimeError, match="ADMIN_API_KEY"):
        create_app()


def test_settings_never_reveal_keys(client):
    body = client.get("/api/settings", headers=ADMIN)
    assert body.json()["is_admin"] and "test-admin-key" not in body.text
    assert not client.get("/api/settings").json()["is_admin"]
    value = body.json()["defaults"] | {"top_k": 7}
    assert client.put("/api/settings", json=value, headers=ADMIN).status_code == 200
    assert client.get("/api/settings").json()["defaults"]["top_k"] == 7
    value["experiment_max_cost_usd"] = 10_000
    assert client.put("/api/settings", json=value, headers=ADMIN).status_code == 422


def test_logs_hold_no_questions_or_keys(client):
    records = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(f"{record.getMessage()} {getattr(record, 'fields', '')}")

    logging.getLogger("doceval").addHandler(Capture())
    body = {"question": "my-private-question", "configs": [RETRIEVAL]}
    client.post("/api/retrieve", json=body, headers=ADMIN)
    text = " ".join(records)
    assert "/api/retrieve" in text or "/retrieve" in text
    assert "my-private-question" not in text and "test-admin-key" not in text


def test_dataset_and_experiment_workflow(client):
    upload(client)
    dataset = client.post("/api/datasets", json={"name": "D"}, headers=ADMIN).json()
    source = {"document": "doc.pdf", "pages": [1], "evidence": "opened in 1932"}
    case = {
        "key": "q1",
        "question": "When did the Aral bridge open?",
        "expected_answer": "1932",
        "answer_type": "numeric",
        "expected_sources": [source],
    }
    base = f"/api/datasets/{dataset['id']}"
    created = client.post(f"{base}/cases", json=case, headers=ADMIN)
    assert created.status_code == 201
    assert client.post(f"{base}/cases", json=case, headers=ADMIN).status_code == 422
    assert client.post(f"{base}/check-sources", headers=ADMIN).json()[0]["checked"]
    review = {"approved": True, "reviewer": "Sam"}
    case_url = f"{base}/cases/{created.json()['id']}"
    assert (
        client.post(f"{case_url}/review", json=review, headers=ADMIN).json()["review_status"]
        == "human_reviewed"
    )
    assert "q1" in client.get(f"{base}/export?format=csv").text

    configs = [{"label": "kw", "retrieval": {**RETRIEVAL, "strategy": "keyword"}, "generation_model": "none"}]
    body = {"name": "E", "dataset_id": dataset["id"], "configs": configs}
    experiment = client.post("/api/experiments", json=body, headers=ADMIN)
    assert experiment.status_code == 202, experiment.text
    url = f"/api/experiments/{experiment.json()['id']}"
    done = wait_for(lambda: (e := client.get(url).json())["status"] == "completed" and e)
    assert done["configs"][0]["metrics"]["deterministic"]["recall_at_k"]["mean"] == 1
    assert client.post(f"{url}/retry", headers=ADMIN).status_code == 422
    assert client.post(f"{url}/cancel", headers=ADMIN).status_code == 409

    row = client.get(f"{url}/results").json()[0]
    detail = client.get(f"/api/results/{row['id']}").json()
    assert detail["case"]["key"] == "q1" and detail["retrieval"]["hits"][0]["page_number"] == 1
    override = {"failure_override": "incorrect_ranking", "notes": "checked", "reviewer": "Sam"}
    assert client.put(f"/api/results/{row['id']}/review", json=override, headers=ADMIN).status_code == 200
    assert client.get("/api/overview").json()["failures"] == {"incorrect_ranking": 1}
    bad = override | {"failure_override": "bogus"}
    assert client.put(f"/api/results/{row['id']}/review", json=bad, headers=ADMIN).status_code == 422
    assert "# E" in client.get(f"{url}/report?format=md").text
    assert client.delete(url, headers=ADMIN).status_code == 204
    assert client.delete(base, headers=ADMIN).status_code == 204


def test_mcp_tools_return_cited_results(add_document):
    from mcp import Client

    from doceval.mcp.server import server

    add_document(PAGES)

    async def session():
        async with Client(server) as client:
            tools = {t.name for t in (await client.list_tools()).tools}
            assert tools == {
                "list_documents",
                "search_documents",
                "ask_document_question",
                "list_evaluation_datasets",
                "get_experiment_results",
            }

            async def call(name, **arguments):
                result = await client.call_tool(name, arguments)
                assert not result.is_error, result.content
                return result.structured_content

            assert (await call("list_documents"))["documents"][0]["filename"] == "doc.pdf"
            hits = (await call("search_documents", query="how many metres long", top_k=1))["hits"]
            assert (hits[0]["document"], hits[0]["page_number"]) == ("doc.pdf", 2)
            answer = await call("ask_document_question", question="Aral bridge opened 1932")
            assert answer["citations"][0]["page_number"] == 1
            assert (await call("list_evaluation_datasets"))["datasets"] == []
            assert (await call("get_experiment_results"))["experiments"] == []
            bad = await client.call_tool("search_documents", {"query": "x", "top_k": 999})
            assert bad.is_error

    anyio.run(session)
