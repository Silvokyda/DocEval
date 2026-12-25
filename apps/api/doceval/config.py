"""Environment-based configuration. Secrets live only here and are never persisted or logged."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1] if len(API_ROOT.parents) > 1 else API_ROOT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", API_ROOT / ".env"), extra="ignore", env_ignore_empty=True
    )

    doceval_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://doceval:doceval@localhost:5433/doceval"
    storage_dir: Path = REPO_ROOT / "storage"
    cors_origins: str = "http://localhost:3000"

    # Required in production. In development an empty key leaves admin routes open on this machine.
    admin_api_key: SecretStr | None = None

    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    anthropic_api_key: SecretStr | None = None
    provider_timeout_seconds: float = 60

    default_embedding_model: str = "local:sentence-transformers/all-MiniLM-L6-v2"
    default_generation_model: str = "local:extractive"
    default_reranker_model: str = "local:Xenova/ms-marco-MiniLM-L-6-v2"

    max_upload_mb: int = Field(default=25, ge=1, le=200)
    max_pdf_pages: int = Field(default=500, ge=1)
    extraction_timeout_seconds: int = 300
    # Part of the time above that may go to finding tables, at roughly 1.5 seconds a page.
    table_detection_seconds: int = 200

    rate_limit_per_minute: int = 120
    expensive_rate_limit_per_minute: int = 20
    # Hard ceilings that runtime settings and experiment requests cannot raise.
    daily_cost_limit_usd: float = 2.0
    max_experiment_cost_usd: float = 2.0
    max_experiment_tokens: int = 2_000_000
    max_experiment_concurrency: int = 8

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
