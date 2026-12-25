import pymupdf
import pytest
from conftest import make_pdf
from sqlalchemy import func, select

from doceval.db import session_scope
from doceval.documents.service import (
    DocumentError,
    DuplicateDocument,
    chunk_page,
    create_document,
    delete_document,
    ensure_index,
    process_document,
    storage_path,
)
from doceval.models import Chunk, Document, Page

LONG = " ".join(f"Sentence number {i} describes item {i * 7}." for i in range(120))


def ingest(content: bytes, filename: str = "doc.pdf") -> Document:
    with session_scope() as session:
        document_id = create_document(session, content, filename).id
    process_document(document_id)
    with session_scope() as session:
        return session.get_one(Document, document_id)


def test_pages_chunks_and_offsets_are_preserved(add_document):
    document_id = add_document(["Alpha page about cats. " + LONG, "Beta page about dogs."])
    with session_scope() as session:
        document = session.get_one(Document, document_id)
        assert (document.status, document.page_count, document.version) == ("ready", 2, 1)
        pages = {p.page_number: p for p in session.scalars(select(Page).filter_by(document_id=document_id))}
        assert "cats" in pages[1].text and "dogs" in pages[2].text
        assert pages[1].char_start == 0 and pages[2].char_start == pages[1].char_end
        chunks = list(
            session.scalars(select(Chunk).filter_by(document_id=document_id).order_by(Chunk.ordinal))
        )
        assert len(chunks) > 2
        assert [c.ordinal for c in chunks] == list(range(len(chunks)))
        for chunk in chunks:
            assert pages[chunk.page_number].text[chunk.char_start : chunk.char_end] == chunk.text


@pytest.mark.parametrize(("size", "overlap"), [(200, 0), (200, 50), (500, 499), (5000, 100)])
def test_chunking_covers_all_text_within_limits(size, overlap):
    spans = chunk_page(LONG, size, overlap)
    assert all(0 < end - start <= size for start, end in spans)
    covered = set()
    for start, end in spans:
        covered.update(range(start, end))
    assert all(LONG[i].isspace() for i in set(range(len(LONG))) - covered)


def test_chunking_edge_cases():
    assert chunk_page("", 200, 20) == []
    assert chunk_page("   \n ", 200, 20) == []
    assert len(chunk_page("x" * 1000, 300, 50)) >= 4  # No whitespace to break on.
    with pytest.raises(ValueError):
        chunk_page("text", 100, 100)


def test_duplicate_is_detected_by_content_not_name():
    content = make_pdf(["Same content in both uploads."])
    with session_scope() as session:
        first = create_document(session, content, "a.pdf").id
    with pytest.raises(DuplicateDocument) as error, session_scope() as session:
        create_document(session, content, "b.pdf")
    assert error.value.existing_id == first


def test_two_different_files_cannot_share_a_name():
    with session_scope() as session:
        create_document(session, make_pdf(["One"]), "same.pdf")
    with pytest.raises(DocumentError, match="already exists"), session_scope() as session:
        create_document(session, make_pdf(["Two"]), "same.pdf")


@pytest.mark.parametrize(
    ("content", "filename", "message"),
    [
        (b"", "a.pdf", "empty"),
        (b"plain text", "a.pdf", "Only PDF"),
        (b"%PDF-1.7 whatever", "a.exe", "Only PDF"),
        (b"%PDF-" + b"0" * 1024 * 1024, "a.pdf", "larger than"),
    ],
)
def test_invalid_uploads_are_rejected(content, filename, message):
    with pytest.raises(DocumentError, match=message), session_scope() as session:
        create_document(session, content, filename)


def test_malformed_pdf_fails_with_a_reason():
    document = ingest(b"%PDF-1.7\nthis is not really a pdf")
    assert document.status == "failed" and document.error


def test_blank_pdf_fails_instead_of_becoming_ready():
    document = ingest(make_pdf([""]))
    assert document.status == "failed" and "no text" in document.error


def image_page(doc: pymupdf.Document) -> None:
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50))
    pixmap.clear_with(120)
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pixmap)


def test_scanned_pdf_is_marked_as_needing_ocr():
    doc = pymupdf.open()
    image_page(doc)
    document = ingest(doc.tobytes())
    assert document.status == "needs_ocr" and document.ocr_pages == [1]
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Chunk)) == 0


def test_partly_scanned_pdf_lists_the_unreadable_pages():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "This page has a normal text layer.")
    image_page(doc)
    document = ingest(doc.tobytes())
    assert document.status == "ready" and document.ocr_pages == [2]


def test_encrypted_pdf_fails():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Secret text")
    content = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    assert "password" in ingest(content).error


def test_reprocessing_replaces_chunks_and_raises_the_version(add_document):
    document_id = add_document([LONG])
    with session_scope() as session:
        before = session.scalar(select(func.count()).select_from(Chunk))
    process_document(document_id)
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Chunk)) == before
        assert session.get_one(Document, document_id).version == 2


def test_delete_removes_rows_and_file(add_document):
    document_id = add_document([LONG])
    assert storage_path(document_id).exists()
    with session_scope() as session:
        delete_document(session, session.get_one(Document, document_id))
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Chunk)) == 0
        assert session.scalar(select(func.count()).select_from(Page)) == 0
    assert not storage_path(document_id).exists()


def test_index_configurations_live_side_by_side(add_document):
    document_id = add_document([LONG])
    small = ensure_index([document_id], 300, 50, "test:hash")
    again = ensure_index([document_id], 300, 50, "test:hash")
    assert small == again
    with session_scope() as session:
        sizes = dict(session.execute(select(Chunk.index_id, func.count()).group_by(Chunk.index_id)).all())
    assert len(sizes) == 2 and sizes[small] == max(sizes.values())
