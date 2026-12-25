"""Document ingestion: validation, extraction, chunking, embedding and indexing."""

import hashlib
import json
import re
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..models import Chunk, Document, IndexConfig, Page, now
from ..observability import log
from ..providers.local_models import embed_texts
from .extract import TABLE_ROW

MIN_PAGE_CHARS = 20  # Fewer visible characters than this means the page has no usable text layer.


class DocumentError(ValueError):
    pass


class DuplicateDocument(DocumentError):
    def __init__(self, existing_id: uuid.UUID):
        super().__init__("This exact file has already been uploaded.")
        self.existing_id = existing_id


def chunk_page(text: str, size: int, overlap: int) -> list[tuple[int, int]]:
    """Split one page into (start, end) spans of at most `size` characters.

    Chunks never cross pages, so a chunk always identifies exactly one citable page. Breaks prefer
    sentence ends, then whitespace, in the last 40% of the window. Table rows are complete on their own:
    a chunk ends between rows where it can, and the next one starts there without overlap.
    """
    if not 0 <= overlap < size:
        raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")
    spans: list[tuple[int, int]] = []
    start, length = 0, len(text)
    while start < length:
        end = min(start + size, length)
        row = text.rfind("\n" + TABLE_ROW, start + 1, end + len(TABLE_ROW)) if end < length else -1
        if row > 0:
            end = row
        elif end < length:
            floor = start + int(size * 0.6)
            sentence_ends = [m.end() for m in re.finditer(r"[.!?]\s+|\n\s*\n", text[floor:end])]
            space = text.rfind(" ", floor, end)
            if sentence_ends:
                end = floor + sentence_ends[-1]
            elif space > floor:
                end = space
        span_start, span_end = start, end
        while span_start < span_end and text[span_start].isspace():
            span_start += 1
        while span_end > span_start and text[span_end - 1].isspace():
            span_end -= 1
        if span_end > span_start:
            spans.append((span_start, span_end))
        if end >= length:
            break
        if row > 0:
            start = end + 1
            continue
        next_start = max(end - overlap, start + 1)
        if overlap:  # Start the overlap on a word boundary.
            boundary = re.search(r"\s", text[next_start:end])
            if boundary:
                next_start += boundary.end()
        start = next_start
    return spans


def storage_path(document_id: uuid.UUID) -> Path:
    # Named by id only: the uploaded filename never reaches the filesystem.
    return get_settings().storage_dir / "documents" / f"{document_id}.pdf"


def create_document(
    session: Session, content: bytes, filename: str, title: str = "", source_url: str | None = None
) -> Document:
    settings = get_settings()
    if not content:
        raise DocumentError("The file is empty.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise DocumentError(f"The file is larger than {settings.max_upload_mb} MB.")
    if not filename.lower().endswith(".pdf") or b"%PDF-" not in content[:1024]:
        raise DocumentError("Only PDF files are accepted.")
    if source_url and not re.match(r"https?://", source_url):
        raise DocumentError("The source URL must start with http:// or https://.")
    checksum = hashlib.sha256(content).hexdigest()
    if existing := session.scalar(select(Document.id).where(Document.checksum == checksum)):
        raise DuplicateDocument(existing)
    clean_name = re.sub(r"[^\w.\- ()]", "_", re.split(r"[\\/]", filename)[-1])[-255:]
    # Evaluation cases refer to documents by filename, so two different files must not share one.
    if session.scalar(select(Document.id).where(Document.filename == clean_name)):
        raise DocumentError(f'A different document named "{clean_name}" already exists.')
    document = Document(
        id=uuid.uuid4(),
        filename=clean_name,
        title=title.strip()[:500] or clean_name.rsplit(".", 1)[0],
        source_url=source_url,
        checksum=checksum,
        size_bytes=len(content),
    )
    path = storage_path(document.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    session.add(document)
    try:
        session.flush()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return document


def delete_document(session: Session, document: Document) -> None:
    session.delete(document)
    session.commit()
    storage_path(document.id).unlink(missing_ok=True)


def _extract(document_id: uuid.UUID) -> dict[str, Any]:
    settings = get_settings()
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable,
                "-m",
                "doceval.documents.extract",
                str(storage_path(document_id)),
                str(settings.max_pdf_pages),
                str(settings.table_detection_seconds),
            ],
            capture_output=True,
            timeout=settings.extraction_timeout_seconds,
            cwd=Path(__file__).resolve().parents[2],
        )
    except subprocess.TimeoutExpired:
        return {"error": "Text extraction took too long and was stopped."}
    if proc.returncode != 0:
        return {"error": "The PDF parser failed on this file."}
    return json.loads(proc.stdout.decode("utf-8").strip().splitlines()[-1])


def default_index() -> tuple[int, int, str]:
    from ..runtime_settings import get_runtime_settings

    s = get_runtime_settings()
    return s.chunk_size, s.chunk_overlap, s.embedding_model


def process_document(document_id: uuid.UUID) -> None:
    """Extract and index a document. All outcomes, including failures, end up in `status`."""
    with session_scope() as session:
        document = session.get(Document, document_id)
        if document is None:
            return
        document.status, document.error = "processing", None
    try:
        extracted = _extract(document_id)
        if "error" in extracted:
            _finish(document_id, "failed", extracted["error"])
            return
        pages = extracted["pages"]
        if skipped := extracted.get("table_pages_skipped"):
            log("table_detection_stopped", document_id=document_id, pages_left_as_plain_text=skipped)
        no_text = [i for i, p in enumerate(pages, 1) if len(re.sub(r"\s", "", p["text"])) < MIN_PAGE_CHARS]
        ocr_pages = [i for i in no_text if pages[i - 1]["has_visuals"]]
        with session_scope() as session:
            session.execute(delete(Page).where(Page.document_id == document_id))
            session.execute(delete(Chunk).where(Chunk.document_id == document_id))
            offset = 0
            for number, page in enumerate(pages, 1):
                end = offset + len(page["text"])
                session.add(
                    Page(
                        document_id=document_id,
                        page_number=number,
                        text=page["text"],
                        char_start=offset,
                        char_end=end,
                    )
                )
                offset = end
            document = session.get_one(Document, document_id)
            document.page_count = len(pages)
            document.ocr_pages = ocr_pages
            document.version += 1
        if len(no_text) == len(pages):
            if ocr_pages:
                _finish(document_id, "needs_ocr", "No text layer: this looks like a scan and needs OCR.")
            else:
                _finish(document_id, "failed", "The PDF contains no text.")
            return
        ensure_index([document_id], *default_index())
        _finish(document_id, "ready", None)
    except Exception as exc:
        log("document_processing_failed", document_id=document_id, exception=type(exc).__name__)
        _finish(document_id, "failed", f"Processing failed ({type(exc).__name__}).")


def _finish(document_id: uuid.UUID, status: str, error: str | None) -> None:
    with session_scope() as session:
        document = session.get(Document, document_id)
        if document:
            document.status, document.error, document.processed_at = status, error, now()
    log("document_processed", document_id=document_id, status=status)


_index_lock = threading.Lock()


def get_index_id(session: Session, chunk_size: int, chunk_overlap: int, embedding_model: str) -> int:
    values = {
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "embedding_model": embedding_model,
    }
    session.execute(insert(IndexConfig).values(**values).on_conflict_do_nothing())
    session.flush()
    return session.scalars(select(IndexConfig.id).filter_by(**values)).one()


def ensure_index(
    document_ids: list[uuid.UUID], chunk_size: int, chunk_overlap: int, embedding_model: str
) -> int:
    """Create any missing chunks for these documents under the given index configuration."""
    with _index_lock:
        with session_scope() as session:
            index_id = get_index_id(session, chunk_size, chunk_overlap, embedding_model)
            done = set(
                session.scalars(select(Chunk.document_id).where(Chunk.index_id == index_id).distinct())
            )
        for document_id in document_ids:
            if document_id in done:
                continue
            with session_scope() as session:
                rows: list[dict[str, Any]] = []
                pages = session.scalars(
                    select(Page).where(Page.document_id == document_id).order_by(Page.page_number)
                )
                for page in pages:
                    for start, end in chunk_page(page.text, chunk_size, chunk_overlap):
                        rows.append(
                            {
                                "id": uuid.uuid4(),
                                "document_id": document_id,
                                "index_id": index_id,
                                "ordinal": len(rows),
                                "page_number": page.page_number,
                                "char_start": start,
                                "char_end": end,
                                "text": page.text[start:end],
                            }
                        )
                if not rows:
                    continue
                vectors = embed_texts([str(r["text"]) for r in rows], embedding_model)
                for row, vector in zip(rows, vectors, strict=True):
                    row["embedding"] = vector
                session.execute(insert(Chunk), rows)
                log("document_indexed", document_id=document_id, index_id=index_id, chunks=len(rows))
        return index_id


def list_documents(session: Session) -> list[dict[str, Any]]:
    size, overlap, model = default_index()
    counts = (
        select(Chunk.document_id, func.count().label("n"))
        .join(IndexConfig)
        .where(
            IndexConfig.chunk_size == size,
            IndexConfig.chunk_overlap == overlap,
            IndexConfig.embedding_model == model,
        )
        .group_by(Chunk.document_id)
        .subquery()
    )
    rows = session.execute(
        select(Document, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.document_id == Document.id)
        .order_by(Document.created_at.desc())
    )
    return [document_dict(d, n) for d, n in rows]


def document_dict(d: Document, chunk_count: int) -> dict[str, Any]:
    return {
        "id": str(d.id),
        "filename": d.filename,
        "title": d.title,
        "source_url": d.source_url,
        "checksum": d.checksum,
        "size_bytes": d.size_bytes,
        "status": d.status,
        "error": d.error,
        "page_count": d.page_count,
        "ocr_pages": d.ocr_pages,
        "chunk_count": chunk_count,
        "version": d.version,
        "created_at": d.created_at.isoformat(),
        "processed_at": d.processed_at.isoformat() if d.processed_at else None,
    }
