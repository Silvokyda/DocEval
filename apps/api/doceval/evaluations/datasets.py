"""Evaluation datasets: validation, versioning, import/export and review state."""

import csv
import io
import json
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..generation.service import normalize
from ..models import Dataset, Document, EvalCase, Page, now

Category = Literal[
    "factual",
    "numerical",
    "multi_page",
    "multi_document",
    "unanswerable",
    "ambiguous",
    "citation_sensitive",
    "prompt_injection",
]


class DatasetError(ValueError):
    pass


class ExpectedSource(BaseModel):
    document: str = Field(min_length=1, max_length=255)
    pages: list[int] = Field(min_length=1)
    evidence: str = ""
    relevance: int = Field(1, ge=1, le=3)
    # Sources with the same name here are alternatives: any one of their pages is enough.
    any_of: str = Field("", max_length=50)

    @model_validator(mode="after")
    def check(self) -> "ExpectedSource":
        if any(p < 1 for p in self.pages):
            raise ValueError("page numbers start at 1")
        return self


class CaseIn(BaseModel):
    key: str = Field(min_length=1, max_length=100, pattern=r"^[\w.\-]+$")
    question: str = Field(min_length=3, max_length=2000)
    expected_answer: str = Field("", max_length=5000)
    answer_type: Literal["text", "numeric"] = "text"
    must_include: list[str] = []
    expected_sources: list[ExpectedSource] = []
    answerable: bool = True
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    category: Category = "factual"
    notes: str = Field("", max_length=5000)

    @model_validator(mode="after")
    def check(self) -> "CaseIn":
        if self.answerable and not self.expected_answer.strip():
            raise ValueError("an answerable question needs an expected answer")
        if self.answerable and not self.expected_sources:
            raise ValueError("an answerable question needs at least one expected source page")
        if not self.answerable and self.expected_sources:
            raise ValueError("an unanswerable question cannot have expected sources")
        return self


CASE_FIELDS = list(CaseIn.model_fields)
_JSON_FIELDS = {"must_include", "expected_sources"}


def case_dict(c: EvalCase) -> dict[str, Any]:
    return {
        "id": str(c.id),
        **{f: getattr(c, f) for f in CASE_FIELDS},
        "review_status": c.review_status,
        "reviewer": c.reviewer,
        "reviewed_at": c.reviewed_at.isoformat() if c.reviewed_at else None,
    }


def dataset_dict(d: Dataset, counts: dict[str, int]) -> dict[str, Any]:
    return {
        "id": str(d.id),
        "name": d.name,
        "description": d.description,
        "version": d.version,
        "read_only": d.read_only,
        "case_count": sum(counts.values()),
        "review_counts": counts,
        "updated_at": d.updated_at.isoformat(),
    }


def list_datasets(session: Session) -> list[dict[str, Any]]:
    counts: dict[uuid.UUID, dict[str, int]] = {}
    for dataset_id, status, n in session.execute(
        select(EvalCase.dataset_id, EvalCase.review_status, func.count()).group_by(
            EvalCase.dataset_id, EvalCase.review_status
        )
    ):
        counts.setdefault(dataset_id, {})[status] = n
    return [
        dataset_dict(d, counts.get(d.id, {})) for d in session.scalars(select(Dataset).order_by(Dataset.name))
    ]


def get_dataset(session: Session, dataset_id: uuid.UUID, for_edit: bool = False) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise LookupError("Dataset not found.")
    if for_edit and dataset.read_only:
        raise DatasetError("This dataset is read-only. Duplicate it to make changes.")
    return dataset


def create_dataset(session: Session, name: str, description: str = "", read_only: bool = False) -> Dataset:
    name = name.strip()
    if not name:
        raise DatasetError("Give the dataset a name.")
    if session.scalar(select(Dataset.id).where(Dataset.name == name)):
        raise DatasetError("A dataset with this name already exists.")
    dataset = Dataset(name=name, description=description, read_only=read_only)
    session.add(dataset)
    session.flush()
    return dataset


def save_case(session: Session, dataset: Dataset, data: CaseIn, case_id: uuid.UUID | None = None) -> EvalCase:
    clash = session.scalar(
        select(EvalCase.id).where(EvalCase.dataset_id == dataset.id, EvalCase.key == data.key)
    )
    if clash and clash != case_id:
        raise DatasetError(f'A case with the key "{data.key}" already exists.')
    values = data.model_dump()
    if case_id is None:
        case = EvalCase(dataset_id=dataset.id, **values)
        session.add(case)
    else:
        found = session.get(EvalCase, case_id)
        if found is None or found.dataset_id != dataset.id:
            raise LookupError("Case not found.")
        case = found
        changed = any(getattr(case, k) != v for k, v in values.items() if k != "notes")
        for k, v in values.items():
            setattr(case, k, v)
        if changed:  # A review covers the content that was reviewed, not later edits.
            case.review_status, case.reviewer, case.reviewed_at = "unreviewed", None, None
    dataset.version += 1
    session.flush()
    return case


def parse_cases(content: str, fmt: str) -> list[CaseIn]:
    """Parse and validate a whole file; any bad row rejects the import with its row number."""
    try:
        if fmt == "json":
            loaded = json.loads(content)
            rows = loaded["cases"] if isinstance(loaded, dict) else loaded
            if not isinstance(rows, list):
                raise DatasetError("Expected a list of cases.")
        else:
            rows = []
            for raw in csv.DictReader(io.StringIO(content.lstrip("\ufeff"))):
                row: dict[str, Any] = {
                    k: v for k, v in raw.items() if k in CASE_FIELDS and v not in (None, "")
                }
                for field in _JSON_FIELDS & row.keys():
                    row[field] = json.loads(row[field])
                rows.append(row)
    except (json.JSONDecodeError, KeyError, csv.Error) as exc:
        raise DatasetError(f"The file is not valid {fmt.upper()} in the expected format.") from exc
    if not rows:
        raise DatasetError("The file contains no cases.")
    cases = []
    for i, row in enumerate(rows, 1):
        try:
            # Review state in the file is ignored: importing is not reviewing.
            cases.append(CaseIn(**{k: v for k, v in row.items() if k in CASE_FIELDS}))
        except (ValidationError, TypeError, AttributeError) as exc:
            detail = (
                exc.errors()[0] if isinstance(exc, ValidationError) else {"loc": (), "msg": "not an object"}
            )
            where = ".".join(str(p) for p in detail["loc"])
            raise DatasetError(f"Case {i}: {where} {detail['msg']}".strip()) from exc
    keys = [c.key for c in cases]
    if len(set(keys)) != len(keys):
        raise DatasetError("Case keys must be unique.")
    return cases


def import_cases(session: Session, dataset: Dataset, cases: list[CaseIn]) -> dict[str, int]:
    """Add new cases and update existing ones by key."""
    existing = {
        k: i for k, i in session.execute(select(EvalCase.key, EvalCase.id).filter_by(dataset_id=dataset.id))
    }
    version = dataset.version
    for case in cases:
        save_case(session, dataset, case, existing.get(case.key))
    dataset.version = version + 1
    updated = sum(c.key in existing for c in cases)
    return {"added": len(cases) - updated, "updated": updated}


def duplicate_dataset(session: Session, source: Dataset, name: str) -> Dataset:
    copy = create_dataset(session, name, source.description)
    skip = {"id", "dataset_id"}
    columns = [c.key for c in EvalCase.__table__.columns if c.key not in skip]
    for case in source.cases:
        session.add(EvalCase(dataset_id=copy.id, **{c: getattr(case, c) for c in columns}))
    session.flush()
    return copy


def export_dataset(dataset: Dataset, fmt: str) -> str:
    rows = [case_dict(c) for c in dataset.cases]
    for row in rows:
        row.pop("id")
    if fmt == "json":
        head = {"name": dataset.name, "description": dataset.description, "version": dataset.version}
        return json.dumps({**head, "cases": rows}, indent=2, ensure_ascii=False)
    out = io.StringIO()
    writer = csv.DictWriter(
        out, [*CASE_FIELDS, "review_status", "reviewer", "reviewed_at"], lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {k: json.dumps(v, ensure_ascii=False) if k in _JSON_FIELDS else v for k, v in row.items()}
        )
    return out.getvalue()


def review_case(session: Session, case: EvalCase, reviewer: str, approved: bool) -> None:
    if approved and not reviewer.strip():
        raise DatasetError("Enter your name to record a review.")
    case.review_status = "human_reviewed" if approved else "unreviewed"
    case.reviewer = reviewer.strip() if approved else None
    case.reviewed_at = now() if approved else None
    session.flush()


def check_sources(session: Session, dataset: Dataset) -> list[dict[str, Any]]:
    """Check that each evidence quote appears word for word on an expected page.

    A pass marks an unreviewed case "source_checked". That shows the quote is real, not that the
    question or answer is right; only a person can set "human_reviewed".
    """
    report = []
    for case in dataset.cases:
        problems = []
        for source in case.expected_sources:
            pages = {
                p.page_number: p.text
                for p in session.scalars(
                    select(Page)
                    .join(Document)
                    .where(Document.filename == source["document"], Page.page_number.in_(source["pages"]))
                )
            }
            missing = [p for p in source["pages"] if p not in pages]
            if missing:
                problems.append(f"{source['document']}: page {missing} not found")
            elif not source["evidence"]:
                problems.append(f"{source['document']}: no evidence quote")
            else:
                joined = " ".join(normalize(pages[p]) for p in sorted(pages))
                # " ... " separates several quotes.
                for part in source["evidence"].split(" ... "):
                    if normalize(part) not in joined:
                        problems.append(f"{source['document']}: quote not found: {part[:60]}")
        checked = bool(case.expected_sources) and not problems
        if checked and case.review_status == "unreviewed":
            case.review_status = "source_checked"
        elif problems and case.review_status == "source_checked":
            case.review_status = "unreviewed"
        report.append({"key": case.key, "checked": checked, "problems": problems})
    session.flush()
    return report
