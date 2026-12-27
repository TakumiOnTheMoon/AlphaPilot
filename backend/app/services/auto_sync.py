"""Phase T: unattended post-close sync pipeline (advisory lock + retry + audit)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.digest import generate_daily_digest
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import SyncJobRun
from app.db.session import get_engine, session_scope
from app.services.notifications import notify_sync_result
from app.worker.alert_job import run_alert_evaluation
from app.worker.market_sync import run_akshare_market_sync

logger = get_logger(__name__)

AUTO_SYNC_JOB_ID = "auto_daily_sync"
AUTO_SYNC_JOB_NAME = "daily_sync_pipeline"
ADVISORY_LOCK_KEY = 728391045127  # fixed 64-bit signed key for this pipeline


@dataclass
class AutoSyncOutcome:
    status: str  # success | failed | skipped
    trigger_type: str
    attempts: int = 0
    records_added: int = 0
    records_updated: int = 0
    duration_ms: int = 0
    error_message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    run_id: int | None = None


def execute_with_retry(
    operation: Callable[[], dict[str, Any]],
    *,
    max_retries: int = 2,
    base_delay_seconds: float = 0.2,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, Any], int, str | None]:
    """Run an operation with exponential backoff; returns (details, attempts, error)."""
    attempts = 0
    last_error: str | None = None
    while attempts <= max(0, int(max_retries)):
        attempts += 1
        try:
            return operation(), attempts, None
        except Exception as exc:  # noqa: BLE001 - pipeline must not crash the host process
            last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("auto sync attempt %s failed: %s", attempts, last_error)
            if attempts <= max(0, int(max_retries)):
                sleep_fn(base_delay_seconds * (2 ** (attempts - 1)))
    return {}, attempts, last_error


def _default_steps(session: Session, *, started: datetime, trigger_type: str) -> dict[str, Any]:
    settings = get_settings()
    details: dict[str, Any] = {}
    added = 0
    updated = 0

    # 1) Incremental daily bar sync (offline no-op in Mock mode; never external in CI).
    if settings.is_mock_provider or not settings.akshare_sync_active:
        details["bars"] = {
            "status": "skipped_mock",
            "bars_written": 0,
            "reason": "Mock provider / AKShare sync disabled",
        }
    else:
        key = f"auto-sync:bars:{started.date().isoformat()}:{trigger_type}"
        sync_outcome = run_akshare_market_sync(trigger="manual", idempotency_key=key)
        if sync_outcome.status == "failed":
            raise RuntimeError(sync_outcome.error or "增量日线同步失败")
        details["bars"] = {
            "status": sync_outcome.status,
            "bars_written": sync_outcome.bars_written,
            "targets_count": sync_outcome.targets_count,
        }
        added += int(sync_outcome.bars_written)

    # 2) Alert rule evaluation (read-only market rules + in-app events).
    alerts = run_alert_evaluation(
        idempotency_key=f"auto-sync:alerts:{started.date().isoformat()}:{trigger_type}"
    )
    details["alerts"] = {
        "status": alerts.job_status,
        "rules_scanned": alerts.rules_scanned,
        "triggered": alerts.triggered,
    }
    added += int(alerts.triggered)

    # 3) Deterministic daily digest (generated in place for the latest trade date).
    digest_row = generate_daily_digest(session)
    details["digest"] = {
        "status": "success",
        "trade_date": digest_row.trade_date.isoformat(),
        "digest_id": digest_row.id,
    }
    existing_digest = session.get(type(digest_row), digest_row.id)
    if existing_digest is not None and (
        existing_digest.updated_at
        and existing_digest.created_at
        and existing_digest.updated_at > existing_digest.created_at
    ):
        updated += 1
    else:
        added += 1
    # F01: optional post-sync lightweight quality audit (never blocks sync main flow).
    if settings.auto_sync_enabled and settings.auto_sync_quality_audit_enabled:
        from app.services.quality_audit_hook import run_post_sync_quality_audit

        details["quality_audit"] = run_post_sync_quality_audit(session)
    # A09: optional daily watchlist digest Telegram push (never blocks sync main flow).
    if settings.watchlist_digest_telegram_enabled:
        from app.services.digest_sync_hook import run_post_sync_digest_hook

        details["watchlist_digest_push"] = run_post_sync_digest_hook(session)
    from app.api.alert_rules import run_post_sync_sentinel_hook

    details["sentinel_alerts"] = run_post_sync_sentinel_hook(session)
    return {"details": details, "records_added": added, "records_updated": updated}


def run_daily_sync_pipeline(
    trigger_type: str = "scheduled",
    *,
    step_fn: Callable[[Session, datetime, str], dict[str, Any]] | None = None,
    retry_max: int | None = None,
    base_delay_seconds: float = 0.2,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> AutoSyncOutcome:
    """Execute one idempotent daily sync pipeline, guarded by an advisory lock.

    The lock is held on a dedicated connection that never runs ORM commits, so
    `pg_advisory_unlock` always executes on the same PostgreSQL session.
    """
    if trigger_type not in {"scheduled", "manual"}:
        raise ValueError("trigger_type 必须为 scheduled 或 manual")
    settings = get_settings()
    max_retries = settings.auto_sync_retry_max if retry_max is None else retry_max
    started = datetime.now(UTC)
    runner = step_fn or (lambda s, st, tr: _default_steps(s, started=st, trigger_type=tr))

    with get_engine().connect() as lock_conn:
        acquired = lock_conn.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": ADVISORY_LOCK_KEY}
        ).scalar()
        lock_conn.commit()
        if not acquired:
            with session_scope() as skip_session:
                skipped = SyncJobRun(
                    job_name=AUTO_SYNC_JOB_NAME,
                    trigger_type=trigger_type,
                    status="skipped",
                    started_at=started,
                    finished_at=datetime.now(UTC),
                    details_json={"reason": "advisory_lock_held"},
                )
                skip_session.add(skipped)
                skip_session.flush()
                return AutoSyncOutcome(
                    status="skipped",
                    trigger_type=trigger_type,
                    details={"reason": "advisory_lock_held"},
                    run_id=skipped.id,
                )
        try:
            with session_scope() as session:
                run = SyncJobRun(
                    job_name=AUTO_SYNC_JOB_NAME,
                    trigger_type=trigger_type,
                    status="running",
                    started_at=started,
                    details_json={},
                )
                session.add(run)
                session.flush()
                result, attempts, error = execute_with_retry(
                    lambda: runner(session, started, trigger_type),
                    max_retries=max_retries,
                    base_delay_seconds=base_delay_seconds,
                    sleep_fn=sleep_fn,
                )
                finished = datetime.now(UTC)
                duration_ms = max(0, int((finished - started).total_seconds() * 1000))
                run.finished_at = finished
                run.duration_ms = duration_ms
                run.records_added = int(result.get("records_added", 0))
                run.records_updated = int(result.get("records_updated", 0))
                run.details_json = result.get("details", {}) | {"attempts": attempts}
                if error is None:
                    run.status = "success"
                else:
                    run.status = "failed"
                    run.error_message = error
                session.flush()
                outcome = AutoSyncOutcome(
                    status=run.status,
                    trigger_type=trigger_type,
                    attempts=attempts,
                    records_added=run.records_added,
                    records_updated=run.records_updated,
                    duration_ms=duration_ms,
                    error_message=error,
                    details=run.details_json,
                    run_id=run.id,
                )
                if settings.notify_telegram_enabled:
                    # Notification failures are swallowed internally; never blocks pipeline.
                    notify_sync_result(run)
                return outcome
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": ADVISORY_LOCK_KEY})
            lock_conn.commit()


def get_auto_sync_next_run_at(now: datetime | None = None) -> datetime | None:
    settings = get_settings()
    trigger = CronTrigger(
        hour=settings.auto_sync_cron_hour,
        minute=settings.auto_sync_cron_minute,
        day_of_week="mon-fri",
        timezone=settings.auto_sync_timezone,
    )
    return trigger.get_next_fire_time(None, now or datetime.now(UTC))


def register_auto_sync_job(scheduler: BackgroundScheduler) -> bool:
    """Register cron job only when AUTO_SYNC_ENABLED=true (Phase T)."""
    settings = get_settings()
    if not settings.auto_sync_enabled:
        return False
    scheduler.add_job(
        _scheduled_daily_sync,
        trigger=CronTrigger(
            hour=settings.auto_sync_cron_hour,
            minute=settings.auto_sync_cron_minute,
            day_of_week="mon-fri",
            timezone=settings.auto_sync_timezone,
        ),
        id=AUTO_SYNC_JOB_ID,
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    return True


def _scheduled_daily_sync() -> None:
    outcome = run_daily_sync_pipeline(trigger_type="scheduled")
    logger.info("auto daily sync finished: status=%s run_id=%s", outcome.status, outcome.run_id)
