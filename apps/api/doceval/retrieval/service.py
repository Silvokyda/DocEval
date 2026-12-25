"""Retrieval strategies. Independent of generation, so retrieval can be evaluated alone."""

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Float, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from ..documents.service import ensure_index
from ..models import Chunk, Document, IndexConfig
from ..providers.local_models import embed_texts, rerank

Strategy = Literal["keyword", "semantic", "hybrid", "hybrid_rerank"]
RRF_K = 60


class RetrievalConfig(BaseModel):
    strategy: Strategy = "hybrid"
    top_k: int = Field(5, ge=1, le=50)
    chunk_size: int = Field(900, ge=200, le=4000)
    chunk_overlap: int = Field(150, ge=0, le=1000)
    embedding_model: str = "local:sentence-transformers/all-MiniLM-L6-v2"
    keyword_weight: float = Field(1.0, ge=0, le=10)
    semantic_weight: float = Field(1.0, ge=0, le=10)
    reranker_model: str = "local:Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = Field(20, ge=1, le=100)
    # Applied to the strategy's final score. Scales differ between strategies; see docs/evaluation.md.
    min_score: float = Field(0.0, ge=0, le=1)

    @model_validator(mode="after")
    def check(self) -> "RetrievalConfig":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        if self.strategy.startswith("hybrid") and self.keyword_weight + self.semantic_weight == 0:
            raise ValueError("Hybrid retrieval needs at least one non-zero weight")
        return self


class Hit(BaseModel):
    rank: int
    chunk_id: str
    document_id: str
    document: str
    title: str
    page_number: int
    char_start: int
    char_end: int
    text: str
    score: float
    components: dict[str, float]


class RetrievalResult(BaseModel):
    strategy: Strategy
    hits: list[Hit]
    timings_ms: dict[str, float]


class IndexMissing(ValueError):
    pass


def ready_documents(session: Session, document_ids: list[uuid.UUID] | None) -> list[uuid.UUID]:
    query = select(Document.id).where(Document.status == "ready")
    if document_ids is not None:
        query = query.where(Document.id.in_(document_ids))
    return list(session.scalars(query))


def _keyword(session: Session, question: str, index_id: int, docs: list[uuid.UUID], limit: int) -> list[Any]:
    # plainto_tsquery ANDs every term, which rarely matches a full question. Switching to OR lets
    # ts_rank order partial matches. The question is a bound parameter throughout.
    parsed = func.replace(cast(func.plainto_tsquery("english", question), Text), "&", "|")
    query = cast(parsed, TSQUERY)
    score = cast(func.ts_rank(Chunk.tsv, query, 1), Float).label("score")
    return list(
        session.execute(
            select(Chunk.id, score)
            .where(Chunk.index_id == index_id, Chunk.document_id.in_(docs), Chunk.tsv.op("@@")(query))
            .order_by(score.desc(), Chunk.document_id, Chunk.ordinal)
            .limit(limit)
        )
    )


def _semantic(
    session: Session, vector: list[float], index_id: int, docs: list[uuid.UUID], limit: int
) -> list[Any]:
    # Exact scan by design: no approximate-index recall loss mixed into the measurements.
    distance = Chunk.embedding.cosine_distance(vector)
    return list(
        session.execute(
            select(Chunk.id, (1 - distance).label("score"))
            .where(Chunk.index_id == index_id, Chunk.document_id.in_(docs))
            .order_by(distance, Chunk.document_id, Chunk.ordinal)
            .limit(limit)
        )
    )


def fuse(
    keyword_ids: list[uuid.UUID], semantic_ids: list[uuid.UUID], keyword_weight: float, semantic_weight: float
) -> list[tuple[uuid.UUID, float]]:
    """Weighted reciprocal rank fusion, scaled so that rank 1 in both lists scores 1.0."""
    scores: dict[uuid.UUID, float] = {}
    for ids, weight in ((keyword_ids, keyword_weight), (semantic_ids, semantic_weight)):
        for rank, chunk_id in enumerate(ids, 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (RRF_K + rank)
    best = (keyword_weight + semantic_weight) / (RRF_K + 1)
    return sorted(((i, s / best) for i, s in scores.items() if s > 0), key=lambda x: (-x[1], str(x[0])))


def retrieve(
    session: Session,
    question: str,
    config: RetrievalConfig,
    document_ids: list[uuid.UUID] | None = None,
    allow_indexing: bool = False,
) -> RetrievalResult:
    docs = ready_documents(session, document_ids)
    if not docs:
        return RetrievalResult(strategy=config.strategy, hits=[], timings_ms={"total": 0.0})

    # Building an index is preparation, not retrieval, so it happens before the clock starts.
    if allow_indexing:
        index_id = ensure_index(docs, config.chunk_size, config.chunk_overlap, config.embedding_model)
    else:
        found = session.scalar(
            select(IndexConfig.id).filter_by(
                chunk_size=config.chunk_size,
                chunk_overlap=config.chunk_overlap,
                embedding_model=config.embedding_model,
            )
        )
        if found is None:
            raise IndexMissing("No index exists for this chunk size, overlap and embedding model.")
        index_id = found

    timings: dict[str, float] = {}
    components: dict[uuid.UUID, dict[str, float]] = {}
    started = time.perf_counter()

    def timed(name: str, since: float) -> None:
        timings[name] = round((time.perf_counter() - since) * 1000, 2)

    def note(rows: list[Any], name: str) -> list[uuid.UUID]:
        for rank, (chunk_id, score) in enumerate(rows, 1):
            components.setdefault(chunk_id, {}).update({f"{name}_rank": rank, f"{name}_score": float(score)})
        return [r[0] for r in rows]

    hybrid = config.strategy in ("hybrid", "hybrid_rerank")
    pool = max(50, config.top_k * 4, config.rerank_candidates) if hybrid else config.top_k
    keyword_ids: list[uuid.UUID] = []
    semantic_ids: list[uuid.UUID] = []
    if hybrid or config.strategy == "keyword":
        t = time.perf_counter()
        keyword_ids = note(_keyword(session, question, index_id, docs, pool), "keyword")
        timed("keyword", t)
    if hybrid or config.strategy == "semantic":
        t = time.perf_counter()
        vector = embed_texts([question], config.embedding_model, is_query=True)[0]
        timed("embed_query", t)
        t = time.perf_counter()
        semantic_ids = note(_semantic(session, vector, index_id, docs, pool), "semantic")
        timed("semantic", t)

    if hybrid:
        ranked = fuse(keyword_ids, semantic_ids, config.keyword_weight, config.semantic_weight)
        for chunk_id, score in ranked:
            components[chunk_id]["rrf_score"] = score
    else:
        ids = keyword_ids or semantic_ids
        ranked = [(i, components[i][f"{config.strategy}_score"]) for i in ids]

    if config.strategy == "hybrid_rerank":
        ranked = ranked[: config.rerank_candidates]
        t = time.perf_counter()
        texts = {
            row.id: row.text
            for row in session.execute(
                select(Chunk.id, Chunk.text).where(Chunk.id.in_([i for i, _ in ranked]))
            )
        }
        scores = rerank(question, [texts[i] for i, _ in ranked], config.reranker_model)
        for (chunk_id, _), score in zip(ranked, scores, strict=True):
            components[chunk_id]["rerank_score"] = score
        # sorted() is stable, so ties keep their fused order.
        ranked = sorted(((i, components[i]["rerank_score"]) for i, _ in ranked), key=lambda x: -x[1])
        timed("rerank", t)

    ranked = [(i, s) for i, s in ranked if s >= config.min_score][: config.top_k]
    rows = {
        chunk.id: (chunk, filename, title)
        for chunk, filename, title in session.execute(
            select(Chunk, Document.filename, Document.title)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_([i for i, _ in ranked]))
        )
    }
    hits = []
    for rank, (chunk_id, score) in enumerate(ranked, 1):
        chunk, filename, title = rows[chunk_id]
        hits.append(
            Hit(
                rank=rank,
                chunk_id=str(chunk_id),
                document_id=str(chunk.document_id),
                document=filename,
                title=title,
                page_number=chunk.page_number,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                text=chunk.text,
                score=round(float(score), 6),
                components={k: round(v, 6) for k, v in components[chunk_id].items()},
            )
        )
    timed("total", started)
    return RetrievalResult(strategy=config.strategy, hits=hits, timings_ms=timings)
