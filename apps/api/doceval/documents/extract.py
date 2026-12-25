"""PDF text extraction.

Runs as `python -m doceval.documents.extract <pdf> <max_pages> <table_seconds>` in a child process, so a
parser crash or an endless file cannot take the API down. Prints one JSON object. Scripts and links in the
PDF are never executed or followed; only text is read.

Plain extraction separates the numbers in a table from their column headings. Simple numeric tables are
therefore rewritten as one self-contained line per row: "Table row: Account: Bank; Closing: 12.00".
Anything ambiguous keeps its plain text, because a wrong heading is worse than a missing one.
"""

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

TABLE_ROW = "Table row: "
MIN_NUMBERS = 4  # Detection is slow, so pages with fewer stand-alone numbers skip it.
_NUMBER = re.compile(r"[(+\-\u2212]?[$\u00a3\u20ac]?\d[\d,]*(\.\d+)?[%)]?")


def _is_number(text: str) -> bool:
    return bool(_NUMBER.fullmatch(text.strip()))


def _cell(text: str) -> str:
    """Join the lines of a cell. Long codes that were wrapped mid-word are put back together."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    wrapped_code = (
        len(lines) > 1
        and len(lines[0]) >= 8
        and re.search(r"[-_:]", lines[0])
        and not any(" " in line for line in lines)
    )
    return ("" if wrapped_code else " ").join(lines)


def _join_wrapped_rows(rows: list[list[str]], numeric: list[int]) -> list[list[str]] | None:
    """Return rows without the false ones made from the last line of a wrapped cell, or None if unsure."""
    joined: list[list[str]] = []
    for row in rows:
        if any(row[i].strip() for i in numeric):
            joined.append(list(row))
            continue
        # No numbers: either the tail of the row above, or a section title, which looks like a new name.
        filled = [i for i, cell in enumerate(row) if cell.strip()]
        if not joined or any("\n" not in joined[-1][i] or row[i].strip()[0].isupper() for i in filled):
            return None
        for i in filled:
            joined[-1][i] += "\n" + row[i]
    return joined


def table_lines(rows: list[list[str | None]]) -> list[str] | None:
    """Label every value with its column heading, or return None if the table is not clear-cut."""
    if len(rows) < 3 or len(rows[0]) < 2 or not rows[0][0]:
        return None
    # None marks a cell merged into the one on its left; those columns share one heading.
    groups: list[tuple[str, list[int]]] = []
    for i, heading in enumerate(rows[0]):
        if heading is None:
            groups[-1][1].append(i)
        elif not heading.strip() or _is_number(heading) and not re.fullmatch(r"(19|20)\d\d", heading.strip()):
            return None
        else:
            groups.append((_cell(heading), [i]))
    if len(groups) < 2:
        return None
    body = [[cell for cell in row if cell is not None] for row in rows[1:]]
    if any(len(row) < len(rows[0]) for row in body):
        return None  # Merged cells.
    numeric = [i for i in range(len(rows[0])) if 2 * sum(_is_number(row[i]) for row in body) > len(body)]
    if not numeric or not (joined := _join_wrapped_rows(body, numeric)):
        return None
    lines = []
    for cells in joined:
        if any("\n" in c.strip() and all(map(_is_number, c.strip().splitlines())) for c in cells):
            return None  # Several rows were read as one.
        values = [(label, " ".join(filter(None, (_cell(cells[i]) for i in at)))) for label, at in groups]
        lines.append(TABLE_ROW + "; ".join(f"{label}: {value}" for label, value in values if value))
    return lines


def _characters(text: str) -> Counter[str]:
    return Counter("".join(text.split()))


def _with_tables(page: Any, plain: str) -> str:
    """Page text with its simple tables rewritten, or `plain` if any character would be lost or repeated."""
    import pymupdf

    parts: list[str] = []
    kept = ""  # The same content before headings are repeated, to compare with the plain text.
    top, found = page.rect.y0, False

    def add_text(until: float) -> None:
        nonlocal kept
        clip = pymupdf.Rect(page.rect.x0, top, page.rect.x1, until)
        text = page.get_text("text", sort=True, clip=clip).replace("\x00", "") if until > top else ""
        kept += text
        if text.strip():
            parts.append(text.strip("\n"))

    tables = page.find_tables(strategy="lines_strict").tables
    for table in sorted(tables, key=lambda t: t.bbox[1]):
        rows = table.extract()
        lines = table_lines(rows)
        if lines is None or table.bbox[1] < top:
            continue
        add_text(table.bbox[1])
        parts.append("\n".join(lines))
        kept += "".join(cell or "" for row in rows for cell in row)
        top, found = table.bbox[3], True
    if not found:
        return plain
    add_text(page.rect.y1)
    return "\n\n".join(parts) + "\n" if _characters(kept) == _characters(plain) else plain


def extract(path: Path, max_pages: int, table_seconds: float = 60) -> dict[str, Any]:
    import pymupdf

    try:
        doc = pymupdf.open(path, filetype="pdf")
    except Exception:
        return {"error": "The file is not a readable PDF."}
    with doc:
        if doc.needs_pass:
            return {"error": "The PDF is password protected."}
        if doc.page_count == 0:
            return {"error": "The PDF has no pages."}
        if doc.page_count > max_pages:
            return {"error": f"The PDF has {doc.page_count} pages; the limit is {max_pages}."}
        pages = []
        # Past the deadline tables stay plain text: a long document must still finish.
        deadline = time.monotonic() + table_seconds
        skipped = 0
        for page in doc.pages():
            try:
                text = page.get_text("text", sort=True).replace("\x00", "")
                has_visuals = bool(page.get_images()) or bool(page.get_drawings())
            except Exception:
                return {"error": f"Page {page.number + 1} could not be read."}
            if sum(map(_is_number, text.split())) >= MIN_NUMBERS:
                if time.monotonic() > deadline:
                    skipped += 1
                else:
                    try:
                        text = _with_tables(page, text)
                    except Exception:  # noqa: S110 - table detection is optional; the plain text is kept
                        pass
            pages.append({"text": text, "has_visuals": has_visuals})
        title = (doc.metadata or {}).get("title") or ""
        return {"title": title, "pages": pages, "table_pages_skipped": skipped}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]))))
