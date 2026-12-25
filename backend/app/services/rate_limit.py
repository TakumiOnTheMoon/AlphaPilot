"""A04: optional in-process sliding-window rate limiter (no external dependencies).

Default disabled (``RATE_LIMIT_ENABLED=false``) -> zero overhead and no interference with tests.
Protects heavy endpoints (batch stress / batch snapshots / CSV exports) from accidental rapid
clicks. Returns standard 429 + Retry-After when exceeded.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from fastapi import HTTPException, Request

DEFAULT_WINDOW_SECONDS = 60.0
DEFAULT_MAX_REQUESTS = 30
# Endpoints guarded when enabled (conservative defaults).
PROTECTED_ENDPOINTS: dict[str, tuple[int, float]] = {
    "/api/v1/research/risk/stress-test/batch": (10, 60.0),
    "/api/v1/research/snapshots/batch": (10, 60.0),
    "/api/v1/research/data-quality/audit": (10, 60.0),
}


@dataclass
class _Window:
    hits: list[float] = field(default_factory=list)


_lock = threading.Lock()
_windows: dict[tuple[str, str], _Window] = {}


def reset_rate_limit() -> None:
    """Test hook: clear all in-process rate-limit windows."""
    with _lock:
        _windows.clear()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def check_rate_limit(
    request: Request,
    *,
    endpoint: str | None = None,
    max_requests: int | None = None,
    window_seconds: float | None = None,
) -> None:
    """Raise 429 with Retry-After when enabled and quota exceeded; no-op when disabled."""
    from app.core.config import get_settings

    if not get_settings().rate_limit_enabled:
        return
    path = endpoint or request.url.path
    limit, span = PROTECTED_ENDPOINTS.get(path, (DEFAULT_MAX_REQUESTS, DEFAULT_WINDOW_SECONDS))
    if max_requests is not None:
        limit = max_requests
    if window_seconds is not None:
        span = window_seconds
    key = (_client_key(request), path)
    now = time.monotonic()
    with _lock:
        win = _windows.get(key)
        if win is None:
            win = _Window()
            _windows[key] = win
        win.hits = [t for t in win.hits if now - t < span]
        if len(win.hits) >= limit:
            retry_after = max(1, int(span - (now - win.hits[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail={
                    "code": "RATE_LIMITED",
                    "detail": "请求过于频繁，请稍后重试",
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "请求过于频繁，请稍后重试",
                    },
                },
                headers={"Retry-After": str(retry_after)},
            )
        win.hits.append(now)
