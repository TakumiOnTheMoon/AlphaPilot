"""Phase K: opt-in AKShare market sync job (manual + scheduled, personal research only).

Deliberately gated off by default: writes to raw_market_data / market_bars with ADR-0004
temporal semantics and ADR-0005 multi-source conflict preservation, never to ledger_transactions.
Every execution is audited in `market_sync_runs` and linked to `job_runs` (ADR-0007).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.enums import JobStatus
from app.db.models import (
    AlertEvent,
    MarketBar,
    MarketSyncRun,
    SecurityMaster,
    WatchlistItem,
)
from app.db.session import session_scope
from app.providers.akshare import SHANGHAI_TZ, AKShareProvider
from app.providers.contracts import BarDTO
from app.worker.akshare_ingestion import (
    filter_quality_bars,
    persist_akshare_bars,
    persist_source_bars,
)
from app.worker.runner import run_job

logger = get_logger(__name__)

SYNC_JOB_ID = "akshare_market_sync"
MAX_BACKFILL_SPAN_DAYS = 365
SYNC_ALERT_RULE_NAME = "行情同步异常"
# Process-local single-flight guard: scheduler + API share one backend process, so this
# prevents overlapping sync/backfill bursts before `run_job` idempotency is even reached.
_SYNC_EXECUTION_LOCK = threading.Lock()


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


def validate_backfill_range(start_date: date, end_date: date, *, today: date | None = None) -> None:
    """Enforce a bounded, historical-only backfill window (Phase L)."""
    current = today or datetime.now(SHANGHAI_TZ).date()
    if start_date > end_date:
        raise ValueError("start_date 不能晚于 end_date")
    if end_date > current:
        raise ValueError("end_date 不能晚于今天")
    if (end_date - start_date).days > MAX_BACKFILL_SPAN_DAYS:
        raise ValueError(f"单次回填跨度不能超过 {MAX_BACKFILL_SPAN_DAYS} 天")


def resolve_backfill_targets(
    session, security_codes: Sequence[str] | None
) -> tuple[list[tuple[SecurityMaster, bool]], list[dict[str, str]]]:
    """Resolve optional explicit backfill codes; empty falls back to sync defaults."""
    if not security_codes:
        return _sync_targets(session), []
    configured_indices = set(parse_index_targets(get_settings().akshare_sync_indices))
    targets: list[tuple[SecurityMaster, bool]] = []
    errors: list[dict[str, str]] = []
    seen: set[int] = set()
    for raw in security_codes:
        token = str(raw).strip().upper()
        if not token:
            continue
        sec: SecurityMaster | None = None
        if "." in token:
            code, _, exchange = token.partition(".")
            if not (len(code) == 6 and code.isdigit() and exchange in {"SH", "SZ", "BJ"}):
                errors.append(
                    {
                        "target": token,
                        "error": "无效的标的代码格式（需为 CODE.EXCHANGE，例如 600000.SH）",
                    }
                )
                continue
            sec = session.execute(
                select(SecurityMaster).where(
                    SecurityMaster.code == code, SecurityMaster.exchange == exchange
                )
            ).scalar_one_or_none()
            if sec is None and (code, exchange) in configured_indices:
                sec = SecurityMaster(
                    code=code,
                    exchange=exchange,
                    name=f"指数 {code}",
                    security_type="index",
                    source="akshare",
                )
                session.add(sec)
                session.flush()
        else:
            code = token
            if not (len(code) == 6 and code.isdigit()):
                errors.append({"target": token, "error": "无效的标的代码格式"})
                continue
            matches = (
                session.execute(
                    select(SecurityMaster)
                    .where(SecurityMaster.code == code)
                    .order_by(SecurityMaster.security_id)
                )
                .scalars()
                .all()
            )
            if matches:
                sec = matches[0]
        if sec is None:
            errors.append({"target": token, "error": "未知标的（security_master 不存在）"})
            continue
        if sec.security_id in seen:
            continue
        seen.add(sec.security_id)
        targets.append((sec, sec.security_type == "index"))
    return targets, errors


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


def _make_fallback_provider() -> Any | None:
    """Opt-in fallback provider (only when MARKET_DATA_FALLBACK_PROVIDER=baostock)."""
    settings = get_settings()
    if not settings.baostock_fallback_active:
        return None
    from app.providers.baostock_provider import BaoStockProvider

    return BaoStockProvider()


def _fetch_target_bars(
    provider: Any,
    sec: SecurityMaster,
    is_index: bool,
    start: date,
    end: date,
    adjust: str,
) -> list[BarDTO]:
    if is_index:
        bars = provider.get_index_daily_bars(sec.code, sec.exchange, start=start, end=end)
    else:
        bars = provider.get_daily_bars(sec.code, sec.exchange, start=start, end=end, adjust=adjust)
    return [b for b in bars if start <= b.trade_date <= end]


def _notify_sync_failure_if_needed(session, run: MarketSyncRun) -> None:
    """Reuse Phase E `alert_events` for failed/partial sync notifications (Phase L)."""
    if run.status not in {"failed", "partial"}:
        return
    key = f"market-sync:{run.id}:{run.status}"
    exists = session.execute(select(AlertEvent.id).where(AlertEvent.idempotency_key == key)).first()
    if exists is not None:
        return
    finished = run.finished_at or datetime.now(UTC)
    details = "; ".join(
        f"{e.get('target', '*')}: {e.get('error', '')}" for e in (run.errors or [])[:3]
    )
    label = "失败" if run.status == "failed" else "部分失败"
    message = (
        f"AKShare {run.trigger} 同步{label}：目标 {run.targets_count}，"
        f"写入 {run.bars_written} 条日线"
        + (f"；错误：{details}" if details else "")
        + f"（sync_run #{run.id}）"
    )
    evidence_ref = {
        "table": "market_sync_runs",
        "record_id": run.id,
        "source": "akshare",
        "revision": 0,
        "disclosed_at": finished.isoformat(),
        "captured_at": finished.isoformat(),
        "quality_status": run.status,
        "field": "status",
    }
    session.add(
        AlertEvent(
            rule_id=None,
            rule_name=SYNC_ALERT_RULE_NAME,
            security_id=None,
            triggered_at=finished,
            business_time=None,
            disclosed_at=None,
            idempotency_key=key,
            message=message,
            evidence_refs=[evidence_ref],
            channel="in_app",
            is_read=False,
        )
    )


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
            _notify_sync_failure_if_needed(session, run)
            return run.id
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to persist market_sync_runs audit: %s", exc)
        return None


def run_akshare_market_sync(
    *,
    trigger: str = "manual",
    idempotency_key: str | None = None,
    provider: AKShareProvider | None = None,
    security_codes: Sequence[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> SyncOutcome:
    """Run an idempotent AKShare sync or controlled historical backfill.

    `trigger="backfill"` requires `start_date`/`end_date`; other triggers run the
    incremental lookback window. A process-local single-flight lock prevents
    overlapping sync/backfill bursts in addition to `run_job` idempotency.
    """
    if trigger == "backfill":
        if start_date is None or end_date is None:
            raise ValueError("回填必须同时指定 start_date 与 end_date")
        validate_backfill_range(start_date, end_date)
    elif start_date is not None or end_date is not None:
        raise ValueError("仅 backfill 触发方式支持 start_date/end_date")
    if not _SYNC_EXECUTION_LOCK.acquire(blocking=False):
        return SyncOutcome(
            status="skipped",
            job_status=JobStatus.SKIPPED.value,
            error="已有行情同步/回填任务正在执行，请稍后重试",
        )
    try:
        return _run_akshare_market_sync_locked(
            trigger=trigger,
            idempotency_key=idempotency_key,
            provider=provider,
            security_codes=security_codes,
            start_date=start_date,
            end_date=end_date,
        )
    finally:
        _SYNC_EXECUTION_LOCK.release()


def _run_akshare_market_sync_locked(
    *,
    trigger: str,
    idempotency_key: str | None,
    provider: AKShareProvider | None,
    security_codes: Sequence[str] | None,
    start_date: date | None,
    end_date: date | None,
) -> SyncOutcome:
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
        fallback_provider = _make_fallback_provider()
        with session_scope() as session:
            resolution_errors: list[dict[str, str]] = []
            if security_codes is not None:
                targets, resolution_errors = resolve_backfill_targets(session, security_codes)
            else:
                targets = _sync_targets(session)
            errors.extend(resolution_errors)
            for sec, is_index in targets:
                label = f"{sec.code}.{sec.exchange}"
                bar_adjust = "none" if is_index else settings.akshare_adjust
                if trigger == "backfill":
                    assert start_date is not None and end_date is not None
                    window_start, window_end = start_date, end_date
                else:
                    window_start = _incremental_start(session, sec, bar_adjust)
                    window_end = datetime.now(SHANGHAI_TZ).date()
                try:
                    raw_bars = _fetch_target_bars(
                        active_provider,
                        sec,
                        is_index,
                        window_start,
                        window_end,
                        settings.akshare_adjust,
                    )
                    accepted, rejected = filter_quality_bars(raw_bars)
                    if rejected:
                        logger.warning(
                            "akshare quality filtered %d bars for %s", len(rejected), label
                        )
                    written += persist_akshare_bars(session, sec, sec.code, accepted, run_id)
                    succeeded += 1
                except Exception as exc:  # noqa: BLE001
                    primary_error = str(exc)[:500]
                    logger.warning("akshare sync failed for %s: %s", label, exc)
                    if fallback_provider is not None:
                        try:
                            fb_bars = _fetch_target_bars(
                                fallback_provider,
                                sec,
                                is_index,
                                window_start,
                                window_end,
                                settings.akshare_adjust,
                            )
                            fb_accepted, fb_rejected = filter_quality_bars(fb_bars)
                            if fb_rejected:
                                logger.warning(
                                    "baostock quality filtered %d bars for %s",
                                    len(fb_rejected),
                                    label,
                                )
                            written += persist_source_bars(
                                session,
                                sec,
                                sec.code,
                                fb_accepted,
                                run_id,
                                source="baostock",
                            )
                            succeeded += 1
                            logger.info(
                                "baostock fallback filled %s after primary failure: %s",
                                label,
                                primary_error,
                            )
                            continue
                        except Exception as fb_exc:  # noqa: BLE001
                            logger.warning("baostock fallback failed for %s: %s", label, fb_exc)
                            errors.append(
                                {
                                    "target": label,
                                    "error": (
                                        f"主源失败: {primary_error}; "
                                        f"备源(baostock)失败: {str(fb_exc)[:250]}"
                                    ),
                                }
                            )
                            continue
                    errors.append({"target": label, "error": primary_error})
            if not errors:
                status = "success"
            elif succeeded > 0:
                status = "partial"
            else:
                status = "failed"
            targets_count = len(targets) + len(resolution_errors)
            sync_run = MarketSyncRun(
                provider="akshare",
                trigger=trigger,
                status=status,
                started_at=started,
                finished_at=datetime.now(UTC),
                duration_ms=int((time.monotonic() - started_mono) * 1000),
                targets_count=targets_count,
                bars_written=written,
                errors=errors,
                job_run_id=run_id,
            )
            session.add(sync_run)
            session.flush()
            _notify_sync_failure_if_needed(session, sync_run)
            sync_ids.append(sync_run.id)
        outcome.status = status
        outcome.targets_count = targets_count
        outcome.bars_written = written
        outcome.errors = errors
        return written

    result = run_job(
        "akshare_market_sync",
        key,
        operation,
        timeout_seconds=(
            settings.akshare_backfill_timeout_seconds
            if trigger == "backfill"
            else settings.akshare_sync_timeout_seconds
        ),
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
