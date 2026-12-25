"""Background work in threads of the API process.

All job state is in PostgreSQL, so a restart loses no results. One worker per queue keeps local models
from competing for the CPU, which would distort latency measurements.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from .db import session_scope
from .documents.service import process_document
from .experiments.runner import mark_interrupted, run_experiment
from .models import Document

_documents = ThreadPoolExecutor(1, thread_name_prefix="documents")
_experiments = ThreadPoolExecutor(1, thread_name_prefix="experiments")


def enqueue_document(document_id: uuid.UUID) -> None:
    _documents.submit(process_document, document_id)


def enqueue_experiment(experiment_id: uuid.UUID) -> None:
    _experiments.submit(run_experiment, experiment_id)


def recover() -> None:
    mark_interrupted()
    with session_scope() as session:
        unfinished = list(
            session.scalars(select(Document.id).where(Document.status.in_(["pending", "processing"])))
        )
    for document_id in unfinished:
        enqueue_document(document_id)
