"""Phase W Stage 3: pluggable abstractions for alert cooldown + quote broadcast.

Two small Protocols isolate the in-process coupling in ``realtime_quotes`` so a future
multi-instance deployment can swap in a DB/Redis-backed implementation without touching the
engine logic. The default implementations are pure in-memory (thread-safe) and keep the exact
same behaviour + performance as the previous global dict / subscriber list.

- ``AlertCooldownStore``: per (rule, symbol) cooldown tracking for realtime quote alerts.
- ``QuoteBroadcaster``: asyncio subscriber fan-out for SSE streams.

No new external dependencies; no DB/network I/O in the defaults.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Hashable, Sequence
from datetime import datetime
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class AlertCooldownStore(Protocol):
    """Tracks the last-fired timestamp per cooldown key (e.g. ``(rule_id, symbol)``)."""

    def last_fired(self, key: Hashable) -> datetime | None: ...

    def is_cooling_down(self, key: Hashable, now: datetime, cooldown_seconds: float) -> bool: ...

    def mark(self, key: Hashable, now: datetime) -> None: ...

    def clear(self) -> None: ...


class InMemoryCooldownStore:
    """Thread-safe in-memory cooldown store (default; matches prior module-global dict)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: dict[Hashable, datetime] = {}

    def last_fired(self, key: Hashable) -> datetime | None:
        with self._lock:
            return self._last.get(key)

    def is_cooling_down(self, key: Hashable, now: datetime, cooldown_seconds: float) -> bool:
        if cooldown_seconds <= 0:
            return False
        with self._lock:
            last = self._last.get(key)
            if last is None:
                return False
            return (now - last).total_seconds() < cooldown_seconds

    def mark(self, key: Hashable, now: datetime) -> None:
        with self._lock:
            self._last[key] = now

    def clear(self) -> None:
        with self._lock:
            self._last.clear()

    def snapshot(self) -> dict[Hashable, datetime]:
        with self._lock:
            return dict(self._last)


@runtime_checkable
class QuoteBroadcaster(Protocol):
    """Fans out live quotes to asyncio subscribers (SSE) with per-subscription symbol filters."""

    def subscribe(self, symbols: Sequence[str] | None = None) -> asyncio.Queue[Any]: ...

    def unsubscribe(self, queue: asyncio.Queue[Any]) -> None: ...

    def broadcast(self, quote: Any) -> None: ...

    @property
    def subscriber_count(self) -> int: ...

    def clear(self) -> None: ...


class _Subscriber:
    __slots__ = ("loop", "queue", "symbols")

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        queue: asyncio.Queue[Any],
        symbols: set[str] | None,
    ) -> None:
        self.loop = loop
        self.queue = queue
        self.symbols = symbols


def _offer_queue(queue: asyncio.Queue[Any], item: Any) -> None:
    """Drop-oldest offer into a bounded queue (mirrors realtime_quotes._offer_queue)."""
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(item)


class InMemoryQuoteBroadcaster:
    """Thread-safe in-process asyncio fan-out (default; matches prior store._subscribers)."""

    def __init__(
        self, *, canonicalize: Any | None = None, symbol_getter: Any | None = None
    ) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[int, _Subscriber] = {}
        self._next_sub_id = 0
        self._canonicalize = canonicalize
        self._symbol_getter = symbol_getter or (lambda q: getattr(q, "symbol", None))

    def _canon(self, raw: str) -> str | None:
        if self._canonicalize is None:
            return raw
        try:
            return str(self._canonicalize(raw))
        except ValueError:
            return None

    def subscribe(self, symbols: Sequence[str] | None = None) -> asyncio.Queue[Any]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=200)
        filter_symbols: set[str] | None = None
        if symbols:
            filter_symbols = set()
            for raw in symbols:
                key = self._canon(raw)
                if key is not None:
                    filter_symbols.add(key)
        with self._lock:
            self._next_sub_id += 1
            sub_id = self._next_sub_id
            self._subscribers[sub_id] = _Subscriber(loop, queue, filter_symbols)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Any]) -> None:
        with self._lock:
            for sub_id, sub in list(self._subscribers.items()):
                if sub.queue is queue:
                    self._subscribers.pop(sub_id, None)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def clear(self) -> None:
        with self._lock:
            self._subscribers.clear()

    def broadcast(self, quote: Any) -> None:
        symbol = self._symbol_getter(quote)
        with self._lock:
            subscribers = list(self._subscribers.values())
        for sub in subscribers:
            if sub.symbols is not None and symbol not in sub.symbols:
                continue
            try:
                sub.loop.call_soon_threadsafe(_offer_queue, sub.queue, quote)
            except RuntimeError:
                # Event loop already closed (client disconnected) -> drop silently.
                continue


# ---- module-level default singletons + swappable hooks ----

_COOLDOWN_STORE: AlertCooldownStore = InMemoryCooldownStore()
_BROADCASTER: QuoteBroadcaster = InMemoryQuoteBroadcaster()


def get_alert_cooldown_store() -> AlertCooldownStore:
    return _COOLDOWN_STORE


def set_alert_cooldown_store(store: AlertCooldownStore) -> None:
    """Swap the active cooldown store (tests / future DB/Redis backend)."""
    global _COOLDOWN_STORE
    _COOLDOWN_STORE = store


def get_quote_broadcaster() -> QuoteBroadcaster:
    return _BROADCASTER


def set_quote_broadcaster(broadcaster: QuoteBroadcaster) -> None:
    """Swap the active quote broadcaster (tests / future cross-instance bus)."""
    global _BROADCASTER
    _BROADCASTER = broadcaster
