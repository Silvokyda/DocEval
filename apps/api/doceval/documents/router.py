import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..jobs import enqueue_document
from ..models import Chunk, Document, Page
from ..security import require_admin
from .service import (
    DuplicateDocument,
    create_document,
    delete_document,
    document_dict,
    list_documents,
    storage_path,
)

router = APIRouter(prefix="/documents", tags=["documents"])
admin = [Depends(require_admin)]


def _get(session: Session, document_id: uuid.UUID) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


@router.get("")
def index() -> list[dict[str, Any]]:
    with session_scope() as session:
        return list_documents(session)


@router.post("", status_code=202, dependencies=admin)
def upload(
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=500)] = "",
    source_url: Annotated[str | None, Form(max_length=2000)] = None,
) -> dict[str, Any]:
    content = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    try:
        with session_scope() as session:
            document = create_document(session, content, file.filename or "", title, source_url or None)
            result = document_dict(document, 0)
    except DuplicateDocument as exc:
        raise HTTPException(409, str(exc)) from exc
    enqueue_document(document.id)
    return result


@router.get("/{document_id}")
def detail(document_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        document = _get(session, document_id)
        chunks = session.scalar(select(func.count()).where(Chunk.document_id == document_id)) or 0
        pages = session.execute(
            select(Page.page_number, func.length(Page.text))
            .where(Page.document_id == document_id)
            .order_by(Page.page_number)
        )
        return document_dict(document, chunks) | {
            "pages": [{"page_number": n, "characters": length} for n, length in pages]
        }


@router.get("/{document_id}/pages/{page_number}")
def page_text(document_id: uuid.UUID, page_number: int) -> dict[str, Any]:
    with session_scope() as session:
        page = session.get(Page, (document_id, page_number))
        if page is None:
            raise HTTPException(404, "Page not found.")
        return {
            "page_number": page.page_number,
            "text": page.text,
            "char_start": page.char_start,
            "char_end": page.char_end,
        }


@router.get("/{document_id}/file")
def file(document_id: uuid.UUID) -> FileResponse:
    with session_scope() as session:
        document = _get(session, document_id)
    path = storage_path(document_id)
    if not path.exists():
        raise HTTPException(404, "The stored file is missing.")
    return FileResponse(
        path, media_type="application/pdf", filename=document.filename, content_disposition_type="inline"
    )


@router.post("/{document_id}/reprocess", status_code=202, dependencies=admin)
def reprocess(document_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        document = _get(session, document_id)
        if document.status in ("pending", "processing"):
            raise HTTPException(409, "This document is already being processed.")
        document.status, document.error = "pending", None
        result = document_dict(document, 0)
    enqueue_document(document_id)
    return result


@router.delete("/{document_id}", status_code=204, dependencies=admin)
def delete(document_id: uuid.UUID) -> Response:
    with session_scope() as session:
        document = _get(session, document_id)
        if document.status == "processing":
            raise HTTPException(409, "Wait for processing to finish before deleting.")
        delete_document(session, document)
    return Response(status_code=204)
