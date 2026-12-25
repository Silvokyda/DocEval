"""Token pricing, usage ledger and the daily spend limit."""

from datetime import UTC, datetime

from sqlalchemy import func, select

from .config import get_settings
from .db import session_scope
from .models import UsageEvent

# USD per million tokens (input, output). List prices drift: treat costs as estimates and check these
# against the provider's pricing page before relying on them.
PRICES: dict[str, tuple[float, float]] = {
    "openai:gpt-4o-mini": (0.15, 0.60),
    "openai:gpt-4.1-mini": (0.40, 1.60),
    "openai:gpt-4.1-nano": (0.10, 0.40),
    "openai:text-embedding-3-small": (0.02, 0.0),
    "gemini:gemini-2.5-flash": (0.30, 2.50),
    "gemini:gemini-2.5-flash-lite": (0.10, 0.40),
    "anthropic:claude-haiku-4-5": (1.00, 5.00),
}
# Deliberately high, so spend limits still bite for a model that is missing from the table.
FALLBACK_PRICE = (5.0, 25.0)


class BudgetExceeded(RuntimeError):
    pass


def is_free(model: str) -> bool:
    return model.partition(":")[0] in {"local", "test", "none"}


def price_known(model: str) -> bool:
    return is_free(model) or model in PRICES


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    if is_free(model):
        return 0.0
    price_in, price_out = PRICES.get(model, FALLBACK_PRICE)
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def spent_today() -> float:
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as session:
        total = session.scalar(
            select(func.coalesce(func.sum(UsageEvent.cost_usd), 0.0)).where(UsageEvent.created_at >= midnight)
        )
    return float(total or 0.0)


def check_daily_budget() -> None:
    limit = get_settings().daily_cost_limit_usd
    if spent_today() >= limit:
        raise BudgetExceeded(f"The daily model spend limit of ${limit:.2f} has been reached.")


def record_usage(model: str, input_tokens: int, output_tokens: int) -> float:
    cost = estimate_cost(model, input_tokens, output_tokens)
    with session_scope() as session:
        session.add(
            UsageEvent(model=model, input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost)
        )
    return cost
