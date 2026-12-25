"""Chat model providers behind one function: complete()."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import get_settings
from ..usage import check_daily_budget, record_usage
from .local_models import ProviderError

MAX_OUTPUT_TOKENS = 2000
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}

GENERATION_MODELS = [
    "local:extractive",
    "openai:gpt-4o-mini",
    "openai:gpt-4.1-mini",
    "gemini:gemini-2.5-flash",
    "gemini:gemini-2.5-flash-lite",
    "anthropic:claude-haiku-4-5",
]


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float


# Deterministic stand-ins for automated tests, addressed as "test:<name>".
TEST_MODELS: dict[str, Callable[[str, str], str]] = {}


def provider_status() -> dict[str, bool]:
    s = get_settings()
    return {
        "local": True,
        "openai": s.openai_api_key is not None,
        "gemini": s.gemini_api_key is not None,
        "anthropic": s.anthropic_api_key is not None,
    }


def validate_model(model: str) -> None:
    """Fail before any work starts if a model id is malformed or its provider has no key."""
    provider, _, name = model.partition(":")
    if model in {"none", "local:extractive"} or (provider == "test" and name in TEST_MODELS):
        return
    if provider not in {"openai", "gemini", "anthropic"} or not name:
        raise ProviderError(f"Unknown generation model: {model}")
    if not provider_status()[provider]:
        raise ProviderError(f"{provider.upper()}_API_KEY is not configured on the server.")


def complete(system: str, user: str, model: str) -> Completion:
    validate_model(model)
    provider, _, name = model.partition(":")
    if provider == "test":
        started = time.perf_counter()
        text = TEST_MODELS[name](system, user)
        latency = (time.perf_counter() - started) * 1000
        return Completion(text, len(system + user) // 4, len(text) // 4, latency, 0.0)
    check_daily_budget()
    if provider == "anthropic":
        text, tokens_in, tokens_out, latency = _anthropic(system, user, name)
    else:
        text, tokens_in, tokens_out, latency = _openai_compatible(system, user, provider, name)
    cost = record_usage(model, tokens_in, tokens_out)
    return Completion(text, tokens_in, tokens_out, latency, cost)


def _post(url: str, headers: dict[str, str], payload: dict[str, Any]) -> tuple[dict[str, Any], float]:
    """POST with retries. Latency covers the successful attempt only, not backoff."""
    message = ""
    for attempt in range(4):
        if attempt:
            time.sleep(2**attempt)
        started = time.perf_counter()
        try:
            response = httpx.post(
                url, headers=headers, json=payload, timeout=get_settings().provider_timeout_seconds
            )
        except httpx.HTTPError as exc:
            message = f"Model request failed ({type(exc).__name__})."
            continue
        latency = (time.perf_counter() - started) * 1000
        if response.status_code == 200:
            return response.json(), latency
        # Some reasoning models accept only their default temperature.
        if response.status_code == 400 and "temperature" in payload and "temperature" in response.text:
            payload = {k: v for k, v in payload.items() if k != "temperature"}
            continue
        message = f"Model provider returned HTTP {response.status_code}."
        if response.status_code not in RETRY_STATUS:
            break
    raise ProviderError(message)


def _openai_compatible(system: str, user: str, provider: str, name: str) -> tuple[str, int, int, float]:
    s = get_settings()
    base, key = (
        (s.openai_base_url, s.openai_api_key)
        if provider == "openai"
        else (s.gemini_base_url, s.gemini_api_key)
    )
    assert key is not None  # validate_model checked it
    body, latency = _post(
        f"{base}/chat/completions",
        {"Authorization": f"Bearer {key.get_secret_value()}"},
        {
            "model": name,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_completion_tokens": MAX_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
        },
    )
    try:
        usage = body["usage"]
        return (
            body["choices"][0]["message"]["content"] or "",
            usage["prompt_tokens"],
            # total - prompt also counts reasoning tokens that some providers report separately.
            max(usage.get("completion_tokens", 0), usage["total_tokens"] - usage["prompt_tokens"]),
            latency,
        )
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("The model provider returned an unexpected response.") from exc


def _anthropic(system: str, user: str, name: str) -> tuple[str, int, int, float]:
    key = get_settings().anthropic_api_key
    assert key is not None
    body, latency = _post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": key.get_secret_value(), "anthropic-version": "2023-06-01"},
        {
            "model": name,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
    )
    try:
        text = "".join(b["text"] for b in body["content"] if b["type"] == "text")
        return text, body["usage"]["input_tokens"], body["usage"]["output_tokens"], latency
    except (KeyError, TypeError) as exc:
        raise ProviderError("The model provider returned an unexpected response.") from exc
