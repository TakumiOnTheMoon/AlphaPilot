"""Phase K: opt-in AKShare market sync job (manual + scheduled, personal research only).

Deliberately gated off by default: writes to raw_market_data / market_bars with ADR-0004
temporal semantics and ADR-0005 multi-source conflict preservation, never to ledger_transactions.
Every execution is audited in `market_sync_runs` and linked to `job_runs` (ADR-0007).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.enums import JobStatus
from app.db.models import MarketBar, MarketSyncRun, SecurityMaster, WatchlistItem
from app.db.session import session_scope
from app.providers.akshare import SHANGHAI_TZ, AKShareProvider
from app.providers.contracts import BarDTO
from app.worker.akshare_ingestion import filter_quality_bars, persist_akshare_bars
from app.worker.runner import run_job

logger = get_logger(__name__)

SYNC_JOB_ID = "akshare_market_sync"


@dataclass
class SyncOutcome:
    status: str
    job_status: str
    targets_count: int = 0
    bars_written: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)
    sync_run_id: int | None = None
    duration_ms: int = 0
    error: str | None = None


def parse_index_targets(raw: str) -> list[tuple[str, str]]:
    """Parse configured core indices like `000001.SH,000300.SH,399006.SZ`."""
    out: list[tuple[str, str]] = []
    for item in raw.split(","):
        token = item.strip().upper()
        if not token:
            continue
        code, sep, exchange = token.partition(".")
        if sep and code.isdigit() and exchange in {"SH", "SZ", "BJ"}:
            pair = (code, exchange)
            if pair not in out:
                out.append(pair)
    return out


def _sync_targets(session) -> list[tuple[SecurityMaster, bool]]:
    """Watchlist stocks + configured core indices, deduplicated by internal security_id."""
    settings = get_settings()
    stocks = (
        session.execute(
            select(SecurityMaster)
            .join(WatchlistItem, WatchlistItem.security_id == SecurityMaster.security_id)
            .where(SecurityMaster.security_type == "stock")
            .order_by(SecurityMaster.security_id)
        )
        .scalars()
        .all()
    )
    targets: list[tuple[SecurityMaster, bool]] = [(s, False) for s in stocks]
    seen = {s.security_id for s in stocks}
    for code, exchange in parse_index_targets(settings.akshare_sync_indices):
        sec = session.execute(
            select(SecurityMaster).where(
                SecurityMaster.code == code, SecurityMaster.exchange == exchange
            )
        ).scalar_one_or_none()
        if sec is None:
            sec = SecurityMaster(
                code=code,
                exchange=exchange,
                name=f"指数 {code}",
                security_type="index",
                source="akshare",
            )
            session.add(sec)
            session.flush()
        if sec.security_id not in seen:
            targets.append((sec, True))
            seen.add(sec.security_id)
    return targets


def _incremental_start(session, sec: SecurityMaster, adjust: str) -> date:
    """Fetch recent window; overlap 3 days with previous akshare bars to fill gaps."""
    settings = get_settings()
    today = datetime.now(SHANGHAI_TZ).date()
    earliest = today - timedelta(days=settings.akshare_sync_lookback_days)
    latest = session.execute(
        select(func.max(MarketBar.trade_date)).where(
            MarketBar.security_id == sec.security_id,
            MarketBar.source == "akshare",
            MarketBar.adjust_type == adjust,
        )
    ).scalar_one_or_none()
    if latest is None:
        return earliest
    return max(latest - timedelta(days=3), earliest)


def _fetch_target_bars(
    provider: AKShareProvider,
    sec: SecurityMaster,
    is_index: bool,
    start: date,
    adjust: str,
) -> list[BarDTO]:
    today = datetime.now(SHANGHAI_TZ).date()
    if is_index:
        bars = provider.get_index_daily_bars(sec.code, sec.exchange, start=start, end=today)
    else:
        bars = provider.get_daily_bars(
            sec.code, sec.exchange, start=start, end=today, adjust=adjust
        )
    return [b for b in bars if start <= b.trade_date <= today]


def _record_failed_sync(
    trigger: str,
    started: datetime,
    duration_ms: int,
    errors: list[dict[str, str]],
    job_run_id: int | None,
) -> int | None:
    try:
        with session_scope() as session:
            run = MarketSyncRun(
                provider="akshare",
                trigger=trigger,
                status="failed",
                started_at=started,
                finished_at=datetime.now(UTC),
                duration_ms=duration_ms,
                targets_count=0,
                bars_written=0,
                errors=errors,
                job_run_id=job_run_id,
            )
            session.add(run)
            session.flush()
            return run.id
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to persist market_sync_runs audit: %s", exc)
        return None


def run_akshare_market_sync(
    *,
    trigger: str = "manual",
    idempotency_key: str | None = None,
    provider: AKShareProvider | None = None,
) -> SyncOutcome:
    """Run an idempotent AKShare sync over watchlist stocks + configured indices."""
    settings = get_settings()
    active_provider = provider or AKShareProvider()
    key = idempotency_key or f"akshare-sync:{trigger}:{uuid4().hex}"
    started = datetime.now(UTC)
    started_mono = time.monotonic()
    errors: list[dict[str, str]] = []
    sync_ids: list[int] = []
    outcome = SyncOutcome(status="failed", job_status="failed")

    def operation(run_id: int) -> int:
        written = 0
        succeeded = 0
        targets: list[tuple[SecurityMaster, bool]] = []
        with session_scope() as session:
            targets = _sync_targets(session)
            for sec, is_index in targets:
                label = f"{sec.code}.{sec.exchange}"
                try:
                    bar_adjust = "none" if is_index else settings.akshare_adjust
                    start = _incremental_start(session, sec, bar_adjust)
                    raw_bars = _fetch_target_bars(
                        active_provider, sec, is_index, start, settings.akshare_adjust
                    )
                    accepted, rejected = filter_quality_bars(raw_bars)
                    if rejected:
                        logger.warning(
                            "akshare quality filtered %d bars for %s", len(rejected), label
                        )
                    written += persist_akshare_bars(session, sec, sec.code, accepted, run_id)
                    succeeded += 1
                except Exception as exc:  # noqa: BLE001
                    errors.append({"target": label, "error": str(exc)[:500]})
                    logger.warning("akshare sync failed for %s: %s", label, exc)
            if not errors:
                status = "success"
            elif succeeded > 0:
                status = "partial"
            else:
                status = "failed"
            sync_run = MarketSyncRun(
                provider="akshare",
                trigger=trigger,
                status=status,
                started_at=started,
                finished_at=datetime.now(UTC),
                duration_ms=int((time.monotonic() - started_mono) * 1000),
                targets_count=len(targets),
                bars_written=written,
                errors=errors,
                job_run_id=run_id,
            )
            session.add(sync_run)
            session.flush()
            sync_ids.append(sync_run.id)
        outcome.status = status
        outcome.targets_count = len(targets)
        outcome.bars_written = written
        outcome.errors = errors
        return written

    result = run_job(
        "akshare_market_sync",
        key,
        operation,
        timeout_seconds=settings.akshare_sync_timeout_seconds,
        max_attempts=1,
    )
    outcome.job_status = result.status
    outcome.duration_ms = int((time.monotonic() - started_mono) * 1000)
    outcome.error = result.error
    if sync_ids:
        outcome.sync_run_id = sync_ids[0]
    elif result.status == JobStatus.SKIPPED.value:
        outcome.status = "skipped"
    elif result.status != JobStatus.SUCCESS.value:
        outcome.status = "failed"
        outcome.sync_run_id = _record_failed_sync(
            trigger,
            started,
            outcome.duration_ms,
            errors + [{"target": "*", "error": result.error or "job failed"}],
            None,
        )
    return outcome


def register_akshare_sync_job(scheduler: BaseScheduler) -> bool:
    """Register the scheduled sync only when the provider and sync gate are both enabled."""
    settings = get_settings()
    if not settings.akshare_sync_active:
        logger.info(
            "akshare scheduled sync disabled (provider=%s, enabled=%s)",
            settings.market_data_provider,
            settings.akshare_sync_enabled,
        )
        return False
    scheduler.add_job(
        _scheduled_market_sync,
        trigger=CronTrigger.from_crontab(settings.akshare_sync_cron, timezone="Asia/Shanghai"),
        id=SYNC_JOB_ID,
        replace_existing=True,
    )
    logger.info(
        "registered akshare market sync job: `%s` (Asia/Shanghai)", settings.akshare_sync_cron
    )
    return True


def _scheduled_market_sync() -> None:
    outcome = run_akshare_market_sync(trigger="scheduled")
    logger.info(
        "scheduled akshare sync finished: status=%s bars=%d errors=%d",
        outcome.status,
        outcome.bars_written,
        len(outcome.errors),
    )
