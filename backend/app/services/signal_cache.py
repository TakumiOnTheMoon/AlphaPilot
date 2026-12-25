"""A07: lightweight in-process TTL cache for low-frequency signal endpoints.

No external dependencies; keys include symbol(s) and execution_mode so stateless and
strict state-machine results never mix. ``clear_signal_cache()`` is provided for tests.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from typing import Any

DEFAULT_SIGNAL_TTL_SECONDS = 30.0

_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}


def signal_cache_key(
    kind: str,
    symbols: Iterable[int | str],
    execution_mode: str,
    *,
    tag: str | None = None,
) -> str:
    """Deterministic cache key including symbols, tag and execution_mode."""
    normalized = ",".join(sorted(str(s) for s in symbols))
    return f"{kind}|{execution_mode}|{tag or ''}|{normalized}"


def get_cached_signal(key: str, *, ttl_seconds: float = DEFAULT_SIGNAL_TTL_SECONDS) -> Any | None:
    """Return a cached payload if present and unexpired, else ``None``."""
    now = time.monotonic()
    with _lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if now - stored_at >= ttl_seconds:
            _cache.pop(key, None)
            return None
        return value


def set_cached_signal(
    key: str, value: Any, *, ttl_seconds: float = DEFAULT_SIGNAL_TTL_SECONDS
) -> None:
    """Store a payload with a monotonic TTL."""
    with _lock:
        _cache[key] = (time.monotonic(), value)


def clear_signal_cache() -> None:
    """Clear all cached signal payloads (test hook / manual invalidation)."""
    with _lock:
        _cache.clear()
