"""Defaults an engineer can change from the Settings page. API keys are never part of this."""

from pydantic import BaseModel, Field, model_validator

from .config import get_settings
from .db import session_scope
from .models import AppSetting


class RuntimeSettings(BaseModel):
    chunk_size: int = Field(900, ge=200, le=4000)
    chunk_overlap: int = Field(150, ge=0, le=1000)
    embedding_model: str = Field(default_factory=lambda: get_settings().default_embedding_model)
    reranker_model: str = Field(default_factory=lambda: get_settings().default_reranker_model)
    generation_model: str = Field(default_factory=lambda: get_settings().default_generation_model)
    prompt_version: str = "v2-strict"
    strategy: str = Field("hybrid", pattern="^(keyword|semantic|hybrid|hybrid_rerank)$")
    top_k: int = Field(5, ge=1, le=50)
    experiment_concurrency: int = Field(1, ge=1)
    experiment_max_tokens: int = Field(500_000, ge=1)
    experiment_max_cost_usd: float = Field(0.5, ge=0)

    @model_validator(mode="after")
    def check(self) -> "RuntimeSettings":
        ceiling = get_settings()
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("Chunk overlap must be smaller than chunk size.")
        if self.experiment_concurrency > ceiling.max_experiment_concurrency:
            raise ValueError(f"Concurrency cannot exceed {ceiling.max_experiment_concurrency}.")
        if self.experiment_max_tokens > ceiling.max_experiment_tokens:
            raise ValueError(f"The token limit cannot exceed {ceiling.max_experiment_tokens}.")
        if self.experiment_max_cost_usd > ceiling.max_experiment_cost_usd:
            raise ValueError(f"The cost limit cannot exceed ${ceiling.max_experiment_cost_usd:.2f}.")
        return self


def get_runtime_settings() -> RuntimeSettings:
    with session_scope() as session:
        row = session.get(AppSetting, "defaults")
        return RuntimeSettings(**(row.value if row else {}))


def save_runtime_settings(value: RuntimeSettings) -> None:
    with session_scope() as session:
        session.merge(AppSetting(key="defaults", value=value.model_dump()))
