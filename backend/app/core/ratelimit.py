"""Simple in-process sliding-window rate limiter for auth endpoints.

Limitation: state is per process. With multiple API replicas move this to Redis (planned).
"""

import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError

_hits: dict[str, deque[float]] = defaultdict(deque)
WINDOW_SECONDS = 60.0


def reset_rate_limits() -> None:
    _hits.clear()


def auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    client = request.client.host if request.client else "unknown"
    key = f"{client}:{request.url.path}"
    now = time.monotonic()
    window = _hits[key]
    while window and now - window[0] > WINDOW_SECONDS:
        window.popleft()
    if len(window) >= settings.auth_rate_limit_per_minute:
        retry = max(1, int(WINDOW_SECONDS - (now - window[0])))
        raise AppError(
            429, "rate_limited", "Too many requests", headers={"Retry-After": str(retry)}
        )
    window.append(now)
