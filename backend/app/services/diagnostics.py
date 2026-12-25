"""Phase Y Stage 2: lightweight self-contained observability / diagnostics service.

- ``record_runtime_event(...)``: persist a small runtime event to ``system_runtime_events``.
  Write failures are swallowed (best-effort) so they can never block or fail a business request.
- ``cleanup_old_runtime_events(retention_days=30)`` / ``cleanup_expired_alert_cooldowns()``:
  housekeeping helpers used by the diagnostics cleanup endpoint.
- ``record_slow_request(...)``: optional slow-request logging gated by ``REQUEST_LOG_SLOW_MS``
  (default 0 = disabled, zero overhead).

No new external dependencies; PostgreSQL-only, never writes the ledger.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import AlertCooldown, SystemRuntimeEvent
from app.db.session import get_engine, session_scope

logger = get_logger(__name__)

_SEVERITIES = {"info", "warning", "error", "critical"}

# A01: in-process TTL cache for diagnostics table-row counts (avoid repeated COUNT(*) scans).
DEFAULT_COUNTS_TTL_SECONDS = 30.0
MAINTENANCE_LOCK_KEY = 728391045922  # dedicated 64-bit PG advisory lock key
DEFAULT_MAINTENANCE_THROTTLE_SECONDS = 3600.0
# A02: bounds to prevent runaway stack traces / oversized JSONB rows.
MAX_EVENT_MESSAGE_CHARS = 1000
MAX_EVENT_PAYLOAD_BYTES = 8192

_counts_lock = threading.Lock()
_counts_cache: dict[str, Any] = {"at": 0.0, "counts": None}
_maintenance_lock = threading.Lock()
_last_maintenance_at: float = 0.0


def reset_table_counts_cache() -> None:
    """Test/reset hook: invalidate the cached whitelist table-row counts."""
    global _counts_cache
    with _counts_lock:
        _counts_cache = {"at": 0.0, "counts": None}


def reset_maintenance_throttle() -> None:
    """Test/reset hook: clear the lightweight maintenance throttle timestamp."""
    global _last_maintenance_at
    with _maintenance_lock:
        _last_maintenance_at = 0.0


def get_cached_table_counts(
    db: Session,
    tables: tuple[str, ...],
    *,
    ttl_seconds: float = DEFAULT_COUNTS_TTL_SECONDS,
    force_refresh: bool = False,
) -> dict[str, int]:
    """Return whitelisted ``{table: COUNT(*)}`` with an in-process TTL cache."""
    global _counts_cache
    now = time.monotonic()
    if not force_refresh:
        with _counts_lock:
            cached_at = float(_counts_cache["at"])
            cached = _counts_cache["counts"]
        if cached is not None and (now - cached_at) < ttl_seconds:
            return dict(cached)
    counts: dict[str, int] = {}
    for table in tables:
        try:
            counts[table] = int(db.execute(text(f'SELECT count(*) FROM "{table}"')).scalar() or 0)
        except Exception:  # noqa: BLE001 - table may be absent
            counts[table] = 0
    with _counts_lock:
        _counts_cache = {"at": time.monotonic(), "counts": dict(counts)}
    return counts


def _preview_maintenance_counts(db: Session, *, retention_days: int) -> dict[str, int]:
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=max(1, int(retention_days)))
    expired_cooldowns = int(
        db.execute(
            select(func.count()).select_from(AlertCooldown).where(AlertCooldown.expires_at <= now)
        ).scalar()
        or 0
    )
    old_events = int(
        db.execute(
            select(func.count())
            .select_from(SystemRuntimeEvent)
            .where(SystemRuntimeEvent.created_at < cutoff)
        ).scalar()
        or 0
    )
    return {"expired_cooldowns_removed": expired_cooldowns, "old_events_removed": old_events}


def run_lightweight_maintenance(
    db: Session,
    *,
    retention_days: int = 30,
    dry_run: bool = False,
    force: bool = False,
    throttle_seconds: float = DEFAULT_MAINTENANCE_THROTTLE_SECONDS,
) -> dict[str, Any]:
    """Throttled + PG-advisory-lock-guarded cleanup of expired cooldowns & old events.

    ``dry_run=True`` returns the preview counts without deleting anything. When throttled or when
    the advisory lock is held, returns ``{"status": "skipped", "reason": ...}`` with zero counts.
    """
    global _last_maintenance_at
    now_mono = time.monotonic()
    if not force and not dry_run:
        with _maintenance_lock:
            if _last_maintenance_at > 0 and (now_mono - _last_maintenance_at) < throttle_seconds:
                return {
                    "status": "skipped",
                    "reason": "throttled",
                    "expired_cooldowns_removed": 0,
                    "old_events_removed": 0,
                    "retention_days": retention_days,
                }
    lock_conn = get_engine().connect()
    try:
        acquired = bool(
            lock_conn.execute(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": MAINTENANCE_LOCK_KEY}
            ).scalar()
        )
        lock_conn.commit()
        if not acquired:
            return {
                "status": "skipped",
                "reason": "advisory_lock_held",
                "expired_cooldowns_removed": 0,
                "old_events_removed": 0,
                "retention_days": retention_days,
            }
        try:
            if dry_run:
                counts = _preview_maintenance_counts(db, retention_days=retention_days)
                return {"status": "dry_run", "retention_days": retention_days, **counts}
            now = datetime.now(UTC)
            cutoff = now - timedelta(days=max(1, int(retention_days)))
            cooldown_res = db.execute(delete(AlertCooldown).where(AlertCooldown.expires_at <= now))
            events_res = db.execute(
                delete(SystemRuntimeEvent).where(SystemRuntimeEvent.created_at < cutoff)
            )
            db.commit()
            with _maintenance_lock:
                _last_maintenance_at = time.monotonic()
            return {
                "status": "success",
                "retention_days": retention_days,
                "expired_cooldowns_removed": int(getattr(cooldown_res, "rowcount", 0) or 0),
                "old_events_removed": int(getattr(events_res, "rowcount", 0) or 0),
            }
        finally:
            try:
                lock_conn.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": MAINTENANCE_LOCK_KEY}
                )
                lock_conn.commit()
            except Exception:  # noqa: BLE001 - best effort unlock
                pass
    finally:
        lock_conn.close()


def _normalize_severity(severity: str | None) -> str:
    value = (severity or "info").strip().lower()
    return value if value in _SEVERITIES else "info"


def _bounded_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Truncate oversized payloads to protect JSONB row size (never raises)."""
    if not payload:
        return {}
    try:
        encoded = json.dumps(payload, ensure_ascii=False, default=str)
        if len(encoded.encode("utf-8")) <= MAX_EVENT_PAYLOAD_BYTES:
            return payload
        return {"truncated": True, "preview": encoded[: MAX_EVENT_PAYLOAD_BYTES // 4]}
    except Exception:  # noqa: BLE001 - non-serializable payload
        return {"truncated": True, "reason": "unserializable"}


def record_runtime_event(
    event_type: str,
    *,
    message: str = "",
    severity: str = "info",
    source: str = "app",
    payload: dict[str, Any] | None = None,
    session_factory: Callable[[], Any] | None = None,
) -> bool:
    """Persist a runtime event; returns True on success, False if it was skipped/failed.

    Never raises: a diagnostics write failure must never block business requests.
    Message and payload are bounded (A02) to avoid oversized JSONB rows.
    """
    try:
        with (session_factory or session_scope)() as session:
            session.add(
                SystemRuntimeEvent(
                    event_type=str(event_type)[:64],
                    severity=_normalize_severity(severity),
                    source=str(source)[:64],
                    message=str(message)[:MAX_EVENT_MESSAGE_CHARS],
                    payload=_bounded_payload(payload),
                )
            )
        return True
    except Exception as exc:  # noqa: BLE001 - best-effort logging only
        logger.warning("record_runtime_event failed (swallowed): %s", exc)
        return False


def record_slow_request(
    path: str,
    method: str,
    duration_ms: float,
    *,
    threshold_ms: int | None = None,
) -> bool:
    """Record a slow request event only when ``REQUEST_LOG_SLOW_MS`` > 0 and exceeded."""
    limit = threshold_ms if threshold_ms is not None else int(get_settings().request_log_slow_ms)
    if limit <= 0 or duration_ms < limit:
        return False
    return record_runtime_event(
        "slow_request",
        message=f"{method} {path} 耗时 {duration_ms:.0f}ms 超过阈值 {limit}ms",
        severity="warning",
        source="http",
        payload={
            "path": path,
            "method": method,
            "duration_ms": round(duration_ms, 2),
            "threshold_ms": limit,
        },
    )


def cleanup_old_runtime_events(
    retention_days: int = 30,
    *,
    now: datetime | None = None,
    session_factory: Callable[[], Any] | None = None,
) -> int:
    """Delete runtime events older than ``retention_days``; returns rows removed."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=max(0, int(retention_days)))
    with (session_factory or session_scope)() as session:
        result = session.execute(
            delete(SystemRuntimeEvent).where(SystemRuntimeEvent.created_at < cutoff)
        )
        return int(getattr(result, "rowcount", 0) or 0)


def cleanup_expired_alert_cooldowns(
    *,
    now: datetime | None = None,
    session_factory: Callable[[], Any] | None = None,
) -> int:
    """Delete expired cooldown rows; returns rows removed."""
    moment = now or datetime.now(UTC)
    with (session_factory or session_scope)() as session:
        result = session.execute(delete(AlertCooldown).where(AlertCooldown.expires_at <= moment))
        return int(getattr(result, "rowcount", 0) or 0)


def count_active_cooldowns(*, now: datetime | None = None, session: Session | None = None) -> int:
    """Number of currently-unexpired alert cooldown keys."""
    moment = now or datetime.now(UTC)

    def _query(sess: Session) -> int:
        return int(
            sess.execute(
                select(func.count())
                .select_from(AlertCooldown)
                .where(AlertCooldown.expires_at > moment)
            ).scalar()
            or 0
        )

    if session is not None:
        return _query(session)
    with session_scope() as sess:
        return _query(sess)


def elapsed_ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000.0
