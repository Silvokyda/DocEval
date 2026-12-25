"""Authentication and rate limits."""

import hmac
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import get_settings


def is_admin(request: Request) -> bool:
    settings = get_settings()
    if settings.admin_api_key is None:
        # create_app() refuses to start in production without a key.
        return settings.doceval_env != "production"
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        token.encode(), settings.admin_api_key.get_secret_value().encode()
    )


def require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(401, "This action needs the admin key. Add it on the Settings page.")


class RateLimiter:
    """Sliding one-minute window per client. In-process: run one API worker, or add a proxy limit."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = defaultdict(
                    deque, {k: v for k, v in self._hits.items() if v and now - v[-1] < 60}
                )
            hits = self._hits[key]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= limit:
                retry = max(1, int(60 - (now - hits[0])))
                raise HTTPException(429, "Too many requests. Try again shortly.", {"Retry-After": str(retry)})
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(request: Request) -> None:
    limiter.check(f"all:{_client(request)}", get_settings().rate_limit_per_minute)


def expensive_rate_limit(request: Request) -> None:
    limiter.check(f"exp:{_client(request)}", get_settings().expensive_rate_limit_per_minute)
