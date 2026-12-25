import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Dataset, EvalCase
from ..security import require_admin
from . import datasets as service
from .datasets import CaseIn

router = APIRouter(prefix="/datasets", tags=["datasets"])
admin = [Depends(require_admin)]


class DatasetIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=5000)


class ImportIn(BaseModel):
    format: Literal["json", "csv"]
    content: str = Field(min_length=1, max_length=5_000_000)


class ReviewIn(BaseModel):
    approved: bool
    reviewer: str = Field("", max_length=200)


def _detail(dataset: Dataset) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for case in dataset.cases:
        counts[case.review_status] = counts.get(case.review_status, 0) + 1
    return service.dataset_dict(dataset, counts) | {"cases": [service.case_dict(c) for c in dataset.cases]}


def _case(session: Session, dataset_id: uuid.UUID, case_id: uuid.UUID) -> EvalCase:
    case = session.get(EvalCase, case_id)
    if case is None or case.dataset_id != dataset_id:
        raise HTTPException(404, "Case not found.")
    return case


@router.get("")
def index() -> list[dict[str, Any]]:
    with session_scope() as session:
        return service.list_datasets(session)


@router.post("", status_code=201, dependencies=admin)
def create(data: DatasetIn) -> dict[str, Any]:
    with session_scope() as session:
        return _detail(service.create_dataset(session, data.name, data.description))


@router.get("/{dataset_id}")
def detail(dataset_id: uuid.UUID) -> dict[str, Any]:
    with session_scope() as session:
        return _detail(service.get_dataset(session, dataset_id))


@router.delete("/{dataset_id}", status_code=204, dependencies=admin)
def delete(dataset_id: uuid.UUID) -> Response:
    with session_scope() as session:
        session.delete(service.get_dataset(session, dataset_id, for_edit=True))
    return Response(status_code=204)


@router.post("/{dataset_id}/duplicate", status_code=201, dependencies=admin)
def duplicate(dataset_id: uuid.UUID, data: DatasetIn) -> dict[str, Any]:
    with session_scope() as session:
        return _detail(
            service.duplicate_dataset(session, service.get_dataset(session, dataset_id), data.name)
        )


@router.post("/{dataset_id}/import", dependencies=admin)
def import_file(dataset_id: uuid.UUID, data: ImportIn) -> dict[str, int]:
    cases = service.parse_cases(data.content, data.format)
    with session_scope() as session:
        return service.import_cases(session, service.get_dataset(session, dataset_id, for_edit=True), cases)


@router.get("/{dataset_id}/export")
def export(dataset_id: uuid.UUID, format: Literal["json", "csv"] = "json") -> Response:
    with session_scope() as session:
        content = service.export_dataset(service.get_dataset(session, dataset_id), format)
    media = "application/json" if format == "json" else "text/csv"
    return Response(
        content, media_type=media, headers={"Content-Disposition": f'attachment; filename="dataset.{format}"'}
    )


@router.post("/{dataset_id}/check-sources", dependencies=admin)
def check_sources(dataset_id: uuid.UUID) -> list[dict[str, Any]]:
    with session_scope() as session:
        return service.check_sources(session, service.get_dataset(session, dataset_id))


@router.post("/{dataset_id}/cases", status_code=201, dependencies=admin)
def add_case(dataset_id: uuid.UUID, data: CaseIn) -> dict[str, Any]:
    with session_scope() as session:
        dataset = service.get_dataset(session, dataset_id, for_edit=True)
        return service.case_dict(service.save_case(session, dataset, data))


@router.put("/{dataset_id}/cases/{case_id}", dependencies=admin)
def update_case(dataset_id: uuid.UUID, case_id: uuid.UUID, data: CaseIn) -> dict[str, Any]:
    with session_scope() as session:
        dataset = service.get_dataset(session, dataset_id, for_edit=True)
        return service.case_dict(service.save_case(session, dataset, data, case_id))


@router.delete("/{dataset_id}/cases/{case_id}", status_code=204, dependencies=admin)
def delete_case(dataset_id: uuid.UUID, case_id: uuid.UUID) -> Response:
    with session_scope() as session:
        dataset = service.get_dataset(session, dataset_id, for_edit=True)
        session.delete(_case(session, dataset_id, case_id))
        dataset.version += 1
    return Response(status_code=204)


@router.post("/{dataset_id}/cases/{case_id}/review", dependencies=admin)
def review_case(dataset_id: uuid.UUID, case_id: uuid.UUID, data: ReviewIn) -> dict[str, Any]:
    # Allowed on read-only datasets: a review records who checked the case and changes no content.
    with session_scope() as session:
        case = _case(session, dataset_id, case_id)
        service.review_case(session, case, data.reviewer, data.approved)
        return service.case_dict(case)
