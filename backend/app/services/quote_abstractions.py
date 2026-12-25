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
from datetime import UTC, datetime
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

    def try_acquire(self, key: Hashable, now: datetime, cooldown_seconds: float) -> bool:
        """Atomically check-and-set: return True (and mark) iff not currently cooling down."""
        if cooldown_seconds <= 0:
            with self._lock:
                self._last[key] = now
            return True
        with self._lock:
            last = self._last.get(key)
            if last is not None and (now - last).total_seconds() < cooldown_seconds:
                return False
            self._last[key] = now
            return True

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


def _cooldown_key_str(key: Hashable) -> str:
    """Stable string key for the PostgreSQL ``alert_key`` column (<=191 chars)."""
    if isinstance(key, tuple):
        text = "|".join(str(part) for part in key)
    else:
        text = str(key)
    return text[:191]


class PostgresCooldownStore:
    """Phase X: PostgreSQL-persisted ``AlertCooldownStore`` (atomic cooldown via ON CONFLICT).

    Uses a single atomic ``INSERT ... ON CONFLICT (alert_key) DO UPDATE ... WHERE
    alert_cooldowns.expires_at <= now()`` so only one caller can (re)acquire an expired slot.
    Safe across multiple app instances sharing the same database. Never touches the ledger.
    """

    def __init__(self, *, session_factory: Any | None = None) -> None:
        self._session_factory = session_factory

    def _sessions(self) -> Any:
        if self._session_factory is not None:
            return self._session_factory
        from app.db.session import session_scope

        return session_scope

    def last_fired(self, key: Hashable) -> datetime | None:
        from sqlalchemy import select

        from app.db.models import AlertCooldown

        alert_key = _cooldown_key_str(key)
        with self._sessions()() as session:
            row = session.execute(
                select(AlertCooldown).where(AlertCooldown.alert_key == alert_key)
            ).scalar_one_or_none()
            if row is None:
                return None
            # expires_at is stored as an absolute expiry; we cannot recover the original fired
            # timestamp, so report the best available proxy (expires_at is always set).
            return row.expires_at

    def is_cooling_down(self, key: Hashable, now: datetime, cooldown_seconds: float) -> bool:
        if cooldown_seconds <= 0:
            return False
        from sqlalchemy import select

        from app.db.models import AlertCooldown

        alert_key = _cooldown_key_str(key)
        with self._sessions()() as session:
            row = session.execute(
                select(AlertCooldown.expires_at).where(AlertCooldown.alert_key == alert_key)
            ).scalar_one_or_none()
            if row is None:
                return False
            return bool(row > now)

    def mark(self, key: Hashable, now: datetime, cooldown_seconds: float = 0.0) -> None:
        """Force-set the cooldown expiry for a key (used when cooldown_seconds is known)."""
        from datetime import timedelta

        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from app.db.models import AlertCooldown

        alert_key = _cooldown_key_str(key)
        expires_at = now + timedelta(seconds=max(0.0, float(cooldown_seconds)))
        with self._sessions()() as session:
            stmt = pg_insert(AlertCooldown).values(alert_key=alert_key, expires_at=expires_at)
            stmt = stmt.on_conflict_do_update(
                index_elements=[AlertCooldown.alert_key],
                set_={"expires_at": expires_at},
            )
            session.execute(stmt)
            session.commit()

    def try_acquire(self, key: Hashable, now: datetime, cooldown_seconds: float) -> bool:
        """Atomic acquire: refresh the slot iff it is absent or expired.

        Returns True when the caller won the slot (may fire the alert), False when an existing
        row is still unexpired (cooling down).
        """
        from datetime import timedelta

        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from app.db.models import AlertCooldown

        alert_key = _cooldown_key_str(key)
        expires_at = now + timedelta(seconds=max(0.0, float(cooldown_seconds)))
        with self._sessions()() as session:
            stmt = pg_insert(AlertCooldown).values(alert_key=alert_key, expires_at=expires_at)
            upsert = stmt.on_conflict_do_update(
                index_elements=[AlertCooldown.alert_key],
                set_={"expires_at": expires_at},
                where=(AlertCooldown.expires_at <= now),
            ).returning(AlertCooldown.alert_key)
            result = session.execute(upsert).scalar_one_or_none()
            session.commit()
            return result is not None

    def clear(self) -> None:
        from sqlalchemy import delete

        from app.db.models import AlertCooldown

        with self._sessions()() as session:
            session.execute(delete(AlertCooldown))
            session.commit()

    def cleanup_expired(self, now: datetime | None = None) -> int:
        """Delete expired cooldown rows; returns the number of rows removed."""
        from sqlalchemy import delete

        from app.db.models import AlertCooldown

        moment = now or datetime.now(UTC)
        with self._sessions()() as session:
            result = session.execute(
                delete(AlertCooldown).where(AlertCooldown.expires_at <= moment)
            )
            session.commit()
            return int(result.rowcount or 0)


def configure_cooldown_backend(settings: Any | None = None) -> AlertCooldownStore:
    """Select + activate the cooldown store from ``ALERT_COOLDOWN_BACKEND`` (memory|db).

    Called at app startup; tests can still override via ``set_alert_cooldown_store``.
    """
    from app.core.config import get_settings

    cfg = settings or get_settings()
    backend = getattr(cfg, "alert_cooldown_backend", "memory")
    store: AlertCooldownStore = (
        PostgresCooldownStore() if backend == "db" else InMemoryCooldownStore()
    )
    set_alert_cooldown_store(store)
    return store
