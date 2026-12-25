"""FastAPI application."""

import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from . import jobs
from .config import get_settings
from .db import session_scope
from .documents.router import router as documents_router
from .documents.service import DocumentError
from .evaluations.datasets import DatasetError
from .evaluations.router import router as datasets_router
from .experiments.report import experiment_summary
from .experiments.router import router as experiments_router
from .experiments.runner import ExperimentError
from .generation.router import router as query_router
from .generation.service import PROMPTS
from .models import Dataset, Document, Experiment
from .observability import configure_logging, log
from .providers.llm import GENERATION_MODELS, provider_status, validate_model
from .providers.local_models import EMBEDDING_MODELS, RERANKER_MODELS, ProviderError
from .retrieval.service import IndexMissing
from .runtime_settings import RuntimeSettings, get_runtime_settings, save_runtime_settings
from .security import is_admin, rate_limit, require_admin
from .usage import PRICES, BudgetExceeded, price_known, spent_today


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    jobs.recover()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    if settings.admin_api_key is None:
        if settings.doceval_env == "production":
            raise RuntimeError("ADMIN_API_KEY must be set in production.")
        log("admin_key_missing", detail="Admin routes are open. Development only.")

    app = FastAPI(title="DocEval API", version="0.1.0", lifespan=lifespan)

    max_body = settings.max_upload_mb * 1024 * 1024 + 1024 * 1024

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = time.perf_counter()
        request_id = uuid.uuid4().hex[:12]
        # Checked before the body is read, so an oversized upload never reaches the disk.
        length = request.headers.get("content-length")
        if "transfer-encoding" in request.headers and length is None:
            response: Response = JSONResponse({"detail": "Content-Length is required."}, 411)
        elif length and (not length.isdigit() or int(length) > max_body):
            response = JSONResponse({"detail": f"The file is larger than {settings.max_upload_mb} MB."}, 413)
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        route = request.scope.get("route")
        log(
            "request",
            request_id=request_id,
            method=request.method,
            route=getattr(route, "path", "unmatched"),
            status=response.status_code,
            ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return response

    # Added last so it is outermost and error responses carry CORS headers too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
    )

    def handler(status: int) -> Callable[[Request, Exception], JSONResponse]:
        return lambda _request, exc: JSONResponse({"detail": str(exc)}, status)

    for error in (DocumentError, DatasetError, ExperimentError):
        app.add_exception_handler(error, handler(422))
    app.add_exception_handler(LookupError, handler(404))
    app.add_exception_handler(IndexMissing, handler(409))
    app.add_exception_handler(BudgetExceeded, handler(429))
    app.add_exception_handler(ProviderError, handler(502))

    api = [Depends(rate_limit)]
    for router in (documents_router, query_router, datasets_router, experiments_router):
        app.include_router(router, prefix="/api", dependencies=api)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/api/overview", tags=["system"], dependencies=api)
    def overview() -> dict[str, Any]:
        with session_scope() as session:
            recent = list(
                session.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(20))
            )
            failures: Counter[str] = Counter()
            for experiment in recent:
                for config in experiment.configs:
                    failures.update(config.metrics.get("failures", {}))
            return {
                "counts": {
                    "documents": session.scalar(
                        select(func.count(Document.id)).where(Document.status == "ready")
                    ),
                    "documents_needing_attention": session.scalar(
                        select(func.count(Document.id)).where(Document.status.in_(["failed", "needs_ocr"]))
                    ),
                    "datasets": session.scalar(select(func.count(Dataset.id))),
                    "experiments": session.scalar(select(func.count(Experiment.id))),
                },
                "experiments": [experiment_summary(e) for e in recent],
                "failures": dict(failures),
            }

    @app.get("/api/settings", tags=["system"], dependencies=api)
    def read_settings(request: Request) -> dict[str, Any]:
        admin = is_admin(request)
        return {
            "defaults": get_runtime_settings().model_dump(),
            "options": {
                "generation_models": GENERATION_MODELS,
                "embedding_models": EMBEDDING_MODELS,
                "reranker_models": RERANKER_MODELS,
                "prompts": PROMPTS,
            },
            "providers": provider_status(),
            "prices": {k: {"input": v[0], "output": v[1]} for k, v in PRICES.items()},
            "is_admin": admin,
            "admin_key_required": settings.admin_api_key is not None,
            "ceilings": {
                "concurrency": settings.max_experiment_concurrency,
                "max_tokens": settings.max_experiment_tokens,
                "max_cost_usd": settings.max_experiment_cost_usd,
                "daily_cost_usd": settings.daily_cost_limit_usd,
                "upload_mb": settings.max_upload_mb,
            },
            "spent_today_usd": spent_today() if admin else None,
        }

    @app.put("/api/settings", tags=["system"], dependencies=[*api, Depends(require_admin)])
    def write_settings(value: RuntimeSettings) -> dict[str, Any]:
        validate_model(value.generation_model)
        save_runtime_settings(value)
        return {"defaults": value.model_dump(), "price_known": price_known(value.generation_model)}

    return app
