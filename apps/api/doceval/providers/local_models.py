"""Embedding and reranking providers.

Model ids are "provider:model". "local" runs sentence-transformers and cross-encoder checkpoints with
ONNX Runtime (fastembed) on the CPU. "test" is a deterministic hash embedding for automated tests.
"""

import hashlib
import math
import re
import threading
from collections.abc import Sequence
from typing import Any

import httpx

from ..config import get_settings
from ..usage import check_daily_budget, record_usage

_lock = threading.Lock()
_loaded: dict[str, Any] = {}

EMBEDDING_MODELS = [
    "local:sentence-transformers/all-MiniLM-L6-v2",
    "local:BAAI/bge-small-en-v1.5",
    "openai:text-embedding-3-small",
]
RERANKER_MODELS = ["local:Xenova/ms-marco-MiniLM-L-6-v2"]


class ProviderError(RuntimeError):
    """A model provider failed. Messages are safe to show: they never contain keys or prompts."""


def _load(kind: str, name: str) -> Any:
    key = f"{kind}:{name}"
    with _lock:
        if key not in _loaded:
            cache_dir = str(get_settings().storage_dir / "models")
            try:
                if kind == "embed":
                    from fastembed import TextEmbedding

                    _loaded[key] = TextEmbedding(name, cache_dir=cache_dir)
                else:
                    from fastembed.rerank.cross_encoder import TextCrossEncoder

                    _loaded[key] = TextCrossEncoder(name, cache_dir=cache_dir)
            except Exception as exc:
                raise ProviderError(f"Could not load local model {name} ({type(exc).__name__}).") from exc
        return _loaded[key]


def _hash_embedding(text: str, dims: int = 256) -> list[float]:
    vector = [0.0] * dims
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
        vector[int.from_bytes(digest[:4]) % dims] += 1.0 if digest[4] % 2 else -1.0
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else [1.0] + [0.0] * (dims - 1)


def embed_texts(texts: Sequence[str], model: str, is_query: bool = False) -> list[list[float]]:
    provider, _, name = model.partition(":")
    if provider == "test":
        return [_hash_embedding(t) for t in texts]
    if provider == "local":
        encoder = _load("embed", name)
        vectors = encoder.query_embed(list(texts)) if is_query else encoder.embed(list(texts), batch_size=32)
        return [v.tolist() for v in vectors]
    if provider == "openai":
        return _embed_openai(texts, name)
    raise ProviderError(f"Unknown embedding model: {model}")


def _embed_openai(texts: Sequence[str], name: str) -> list[list[float]]:
    settings = get_settings()
    if settings.openai_api_key is None:
        raise ProviderError("OPENAI_API_KEY is not configured on the server.")
    out: list[list[float]] = []
    for i in range(0, len(texts), 128):
        check_daily_budget()
        try:
            response = httpx.post(
                f"{settings.openai_base_url}/embeddings",
                headers={"Authorization": f"Bearer {settings.openai_api_key.get_secret_value()}"},
                json={"model": name, "input": list(texts[i : i + 128])},
                timeout=settings.provider_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Embedding request failed ({type(exc).__name__}).") from exc
        if response.status_code != 200:
            raise ProviderError(f"Embedding provider returned HTTP {response.status_code}.")
        body = response.json()
        record_usage(f"openai:{name}", body["usage"]["prompt_tokens"], 0)
        out.extend(d["embedding"] for d in sorted(body["data"], key=lambda d: d["index"]))
    return out


def rerank(query: str, texts: Sequence[str], model: str) -> list[float]:
    """Relevance of each text to the query, squashed to 0-1."""
    provider, _, name = model.partition(":")
    if not texts:
        return []
    if provider == "test":
        q = set(re.findall(r"[a-z0-9]+", query.lower()))
        return [len(q & set(re.findall(r"[a-z0-9]+", t.lower()))) / max(1, len(q)) for t in texts]
    if provider != "local":
        raise ProviderError(f"Unknown reranker model: {model}")
    logits = _load("rerank", name).rerank(query, list(texts), batch_size=16)
    return [1 / (1 + math.exp(-max(-60.0, min(60.0, float(x))))) for x in logits]
