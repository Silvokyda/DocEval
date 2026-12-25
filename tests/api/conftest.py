"""Tests use a real PostgreSQL with pgvector, and mocked model providers.

TEST_DATABASE_URL selects the server; without it a private embedded one is started. Every xdist
worker gets its own database, which is dropped and recreated at the start of the run.
"""

import os
import tempfile
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import psycopg
import pymupdf
import pytest

REPO = Path(__file__).resolve().parents[2]


def _prepare_environment() -> None:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        import pgserver

        data_dir = REPO / "storage" / "pg-test"
        data_dir.mkdir(parents=True, exist_ok=True)
        base = pgserver.get_server(data_dir, cleanup_mode=None).get_uri()
    base = base.replace("postgresql+psycopg://", "postgresql://")
    name = f"doceval_test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
    with psycopg.connect(base, autocommit=True) as connection:
        connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        connection.execute(f'CREATE DATABASE "{name}"')
    url = base.rsplit("/", 1)[0] + f"/{name}"
    os.environ.update(
        DOCEVAL_ENV="test",
        DATABASE_URL=url.replace("postgresql://", "postgresql+psycopg://", 1),
        STORAGE_DIR=tempfile.mkdtemp(prefix="doceval-test-"),
        ADMIN_API_KEY="test-admin-key",
        DEFAULT_EMBEDDING_MODEL="test:hash",
        DEFAULT_RERANKER_MODEL="test:overlap",
        MAX_UPLOAD_MB="1",
        RATE_LIMIT_PER_MINUTE="100000",
        EXPENSIVE_RATE_LIMIT_PER_MINUTE="100000",
    )


_prepare_environment()

from doceval.cli import migrate  # noqa: E402
from doceval.config import get_settings  # noqa: E402
from doceval.db import get_engine, session_scope  # noqa: E402
from doceval.documents.service import create_document, process_document  # noqa: E402
from doceval.models import Base  # noqa: E402
from doceval.providers.llm import TEST_MODELS  # noqa: E402
from doceval.retrieval.service import RetrievalConfig  # noqa: E402

if not os.environ.get("DOCEVAL_REAL_PROVIDER_MODEL"):
    # Whatever keys this machine has, ordinary tests cannot reach a paid provider.
    get_settings().openai_api_key = None
    get_settings().gemini_api_key = None
    get_settings().anthropic_api_key = None


def make_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=10)
    return doc.tobytes()


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    migrate()


@pytest.fixture(autouse=True)
def clean() -> Iterator[None]:
    yield
    TEST_MODELS.clear()
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as connection:
        connection.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")


@pytest.fixture
def add_document() -> Callable[..., uuid.UUID]:
    def add(pages: list[str], filename: str = "doc.pdf") -> uuid.UUID:
        with session_scope() as session:
            document_id = create_document(session, make_pdf(pages), filename).id
        process_document(document_id)
        return document_id

    return add


@pytest.fixture
def config() -> Callable[..., RetrievalConfig]:
    def make(strategy: str = "hybrid", **kwargs: object) -> RetrievalConfig:
        return RetrievalConfig(
            strategy=strategy,  # type: ignore[arg-type]
            embedding_model="test:hash",
            reranker_model="test:overlap",
            **kwargs,  # type: ignore[arg-type]
        )

    return make
