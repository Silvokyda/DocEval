"""PDF text extraction.

Runs as `python -m doceval.documents.extract <pdf> <max_pages>` in a child process, so a parser crash
or an endless file cannot take the API down. Prints one JSON object. Scripts and links in the PDF are
never executed or followed; only text is read.
"""

import json
import sys
from pathlib import Path
from typing import Any


def extract(path: Path, max_pages: int) -> dict[str, Any]:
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
        for page in doc.pages():
            try:
                text = page.get_text("text", sort=True).replace("\x00", "")
                has_visuals = bool(page.get_images()) or bool(page.get_drawings())
            except Exception:
                return {"error": f"Page {page.number + 1} could not be read."}
            pages.append({"text": text, "has_visuals": has_visuals})
        return {"title": (doc.metadata or {}).get("title") or "", "pages": pages}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(json.dumps(extract(Path(sys.argv[1]), int(sys.argv[2]))))
