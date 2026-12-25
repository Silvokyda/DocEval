"""Retrieval playground and question answering."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..db import session_scope
from ..providers.llm import validate_model
from ..retrieval.service import RetrievalConfig, retrieve
from ..security import expensive_rate_limit, is_admin
from ..usage import is_free
from .service import answer_question

router = APIRouter(tags=["query"], dependencies=[Depends(expensive_rate_limit)])


class RetrieveIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    configs: list[RetrievalConfig] = Field(min_length=1, max_length=6)
    document_ids: list[uuid.UUID] | None = None


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    retrieval: RetrievalConfig = RetrievalConfig()
    generation_model: str = "local:extractive"
    prompt_version: str = "v2-strict"
    document_ids: list[uuid.UUID] | None = None


def ask(session: Any, data: AskIn, allow_indexing: bool) -> dict[str, Any]:
    """Shared by the REST API and the MCP server."""
    retrieved = retrieve(session, data.question, data.retrieval, data.document_ids, allow_indexing)
    answer = answer_question(data.question, retrieved.hits, data.generation_model, data.prompt_version)
    return {
        **answer.model_dump(),
        "retrieval_ms": retrieved.timings_ms["total"],
        "retrieval": retrieved.model_dump(),
    }


def _check_paid(request: Request, *models: str) -> None:
    if not all(is_free(m) for m in models) and not is_admin(request):
        raise HTTPException(401, "Paid models need the admin key. Add it on the Settings page.")


@router.post("/retrieve")
def retrieve_endpoint(data: RetrieveIn, request: Request) -> list[dict[str, Any]]:
    _check_paid(request, *(c.embedding_model for c in data.configs))
    with session_scope() as session:
        return [
            retrieve(session, data.question, c, data.document_ids, is_admin(request)).model_dump()
            for c in data.configs
        ]


@router.post("/ask")
def ask_endpoint(data: AskIn, request: Request) -> dict[str, Any]:
    _check_paid(request, data.generation_model, data.retrieval.embedding_model)
    validate_model(data.generation_model)
    if data.generation_model == "none":
        raise HTTPException(422, "Choose a generation model.")
    with session_scope() as session:
        return ask(session, data, is_admin(request))
