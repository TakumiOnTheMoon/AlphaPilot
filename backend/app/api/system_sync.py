"""Phase K: data-source status and manual AKShare sync endpoints.

Read-only status is always available; manual sync is rejected in mock mode, when the
optional AKShare dependency is missing, or during the configured cooldown window.
"""

from __future__ import annotations

import importlib.util
import math
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.system_sync_schemas import (
    AutoSyncRunOut,
    AutoSyncStatusResponse,
    AutoSyncTriggerResponse,
    BackfillRequest,
    DataSourceResponse,
    NotificationStatusResponse,
    NotificationTestResponse,
    SyncErrorOut,
    SyncNowResponse,
    SyncRunListResponse,
    SyncRunOut,
)
from app.core.config import get_settings
from app.db.models import MarketSyncRun, SyncJobRun
from app.providers.akshare import AKShareProvider
from app.providers.factory import get_market_data_provider
from app.services import notifications
from app.services.auto_sync import (
    get_auto_sync_next_run_at,
    run_daily_sync_pipeline,
)
from app.worker.market_sync import (
    run_akshare_market_sync,
    validate_backfill_range,
)

router = APIRouter(tags=["system"])


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code, detail={"error": {"code": code, "message": message}}
    )


def _latest_sync(db: Session) -> MarketSyncRun | None:
    return (
        db.execute(select(MarketSyncRun).order_by(MarketSyncRun.id.desc()).limit(1))
        .scalars()
        .first()
    )


def _sync_run_out(run: MarketSyncRun) -> SyncRunOut:
    return SyncRunOut(
        id=run.id,
        provider=run.provider,
        trigger=run.trigger,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        targets_count=run.targets_count,
        bars_written=run.bars_written,
        errors=[
            SyncErrorOut(target=e.get("target", ""), error=e.get("error", "")) for e in run.errors
        ],
    )


@router.get("/system/data-source", response_model=DataSourceResponse)
def get_data_source(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DataSourceResponse:
    settings = get_settings()
    provider = get_market_data_provider()
    health = provider.health_check()
    last = _latest_sync(db)
    return DataSourceResponse(
        provider=settings.market_data_provider,
        is_mock=settings.is_mock_provider,
        usage_boundary=getattr(provider, "usage_boundary", None),
        akshare_installed=importlib.util.find_spec("akshare") is not None,
        provider_healthy=health.healthy,
        provider_message=health.message,
        sync_enabled=settings.akshare_sync_active,
        scheduler_enabled=settings.scheduler_enabled,
        sync_cron=settings.akshare_sync_cron,
        request_interval_sec=settings.akshare_request_interval_sec,
        adjust=settings.akshare_adjust,
        lookback_days=settings.akshare_sync_lookback_days,
        cooldown_sec=settings.akshare_sync_cooldown_sec,
        last_sync=_sync_run_out(last) if last is not None else None,
    )


def _auto_sync_run_out(run: SyncJobRun) -> AutoSyncRunOut:
    return AutoSyncRunOut(
        id=run.id,
        job_name=run.job_name,
        trigger_type=run.trigger_type,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        records_added=run.records_added,
        records_updated=run.records_updated,
        error_message=run.error_message,
        details_json=run.details_json or {},
    )


def _auto_sync_message(outcome_status: str, outcome_error: str | None = None) -> str:
    if outcome_status == "success":
        return "盘后同步流水线执行成功"
    if outcome_status == "skipped":
        return "已有同步任务持有锁，本次跳过"
    return outcome_error or "盘后同步流水线执行失败"


@router.get("/system/sync-status", response_model=AutoSyncStatusResponse)
def get_sync_status(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AutoSyncStatusResponse:
    """Unattended sync pipeline status: cron plan, next run and recent 20 audit rows."""
    settings = get_settings()
    total = int(db.execute(select(func.count()).select_from(SyncJobRun)).scalar() or 0)
    rows = db.execute(select(SyncJobRun).order_by(SyncJobRun.id.desc()).limit(20)).scalars().all()
    return AutoSyncStatusResponse(
        enabled=settings.auto_sync_enabled,
        timezone=settings.auto_sync_timezone,
        cron=f"{settings.auto_sync_cron_minute} {settings.auto_sync_cron_hour} * * 1-5",
        retry_max=settings.auto_sync_retry_max,
        next_run_at=get_auto_sync_next_run_at() if settings.auto_sync_enabled else None,
        scheduler_enabled=settings.scheduler_enabled,
        realtime_quotes_mode=settings.realtime_quotes_mode,
        last_status=rows[0].status if rows else None,
        total=total,
        history=[_auto_sync_run_out(r) for r in rows],
    )


@router.post("/system/auto-sync/run", response_model=AutoSyncTriggerResponse)
def trigger_auto_sync(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AutoSyncTriggerResponse:
    """Manually run the daily sync pipeline once (shares advisory lock + audit table)."""
    outcome = run_daily_sync_pipeline(trigger_type="manual")
    run = db.get(SyncJobRun, outcome.run_id) if outcome.run_id is not None else None
    if outcome.status == "failed":
        raise _error(502, "sync_failed", outcome.error_message or "盘后同步流水线执行失败")
    return AutoSyncTriggerResponse(
        message=_auto_sync_message(outcome.status, outcome.error_message),
        status=outcome.status,
        run=_auto_sync_run_out(run) if run is not None else None,
    )


@router.post("/system/sync-now", response_model=SyncNowResponse)
def sync_now(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SyncNowResponse:
    settings = get_settings()
    if settings.auto_sync_enabled:
        pipeline_outcome = run_daily_sync_pipeline(trigger_type="manual")
        if pipeline_outcome.status == "skipped":
            raise _error(409, "sync_duplicate", "已有同步任务正在执行，请稍后重试")
        if pipeline_outcome.status == "failed":
            raise _error(
                502, "sync_failed", pipeline_outcome.error_message or "盘后同步流水线执行失败"
            )
        now = datetime.now(UTC)
        return SyncNowResponse(
            message=f"盘后同步流水线完成（新增 {pipeline_outcome.records_added}，更新 {pipeline_outcome.records_updated}）",
            sync=SyncRunOut(
                id=pipeline_outcome.run_id or 0,
                provider="pipeline",
                trigger="manual",
                status=pipeline_outcome.status,
                started_at=now,
                finished_at=now,
                duration_ms=pipeline_outcome.duration_ms,
                targets_count=1,
                bars_written=pipeline_outcome.records_added,
                errors=[],
            ),
        )
    provider = get_market_data_provider()
    if settings.is_mock_provider:
        raise _error(
            400,
            "mock_mode",
            "当前为 Mock 离线数据模式，无法同步真实行情；需显式启用 AKShare（仅限个人研究/非商用）。",
        )
    health = provider.health_check()
    if not health.healthy:
        raise _error(400, "akshare_unavailable", health.message)

    now = datetime.now(UTC)
    last = _latest_sync(db)
    cooldown = settings.akshare_sync_cooldown_sec
    if cooldown > 0 and last is not None and last.started_at is not None:
        started_at = last.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=UTC)
        elapsed = (now - started_at).total_seconds()
        if elapsed < cooldown:
            remaining = max(1, math.ceil(cooldown - elapsed))
            raise _error(429, "sync_cooldown", f"同步过于频繁，请 {remaining} 秒后重试")

    key = f"akshare-sync:manual:{int(now.timestamp()) // max(1, cooldown)}"
    active_provider = provider if isinstance(provider, AKShareProvider) else None
    outcome = run_akshare_market_sync(
        trigger="manual", idempotency_key=key, provider=active_provider
    )
    if outcome.job_status == "skipped":
        raise _error(409, "sync_duplicate", "已有同步任务正在执行，请稍后重试")
    run = db.get(MarketSyncRun, outcome.sync_run_id) if outcome.sync_run_id else None
    if run is None:
        raise _error(502, "sync_failed", outcome.error or "同步失败，请查看系统日志")
    if outcome.status == "failed":
        message = "同步失败，请稍后重试"
    elif outcome.status == "partial":
        message = f"部分同步完成（{len(outcome.errors)} 个标的失败）"
    else:
        message = f"同步完成，写入 {outcome.bars_written} 条日线"
    return SyncNowResponse(message=message, sync=_sync_run_out(run))


@router.post("/system/backfill", response_model=SyncNowResponse)
def backfill(
    payload: BackfillRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SyncNowResponse:
    """Controlled historical backfill (AKShare only; bounded span; audited)."""
    settings = get_settings()
    provider = get_market_data_provider()
    if settings.is_mock_provider:
        raise _error(
            400,
            "mock_mode",
            "当前为 Mock 离线数据模式，无法历史回填；需显式启用 AKShare（仅限个人研究/非商用）。",
        )
    health = provider.health_check()
    if not health.healthy:
        raise _error(400, "akshare_unavailable", health.message)
    try:
        validate_backfill_range(payload.start_date, payload.end_date)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    key = f"akshare-backfill:{int(datetime.now(UTC).timestamp())}:{uuid4().hex[:8]}"
    active_provider = provider if isinstance(provider, AKShareProvider) else None
    outcome = run_akshare_market_sync(
        trigger="backfill",
        idempotency_key=key,
        provider=active_provider,
        security_codes=payload.security_codes,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    if outcome.job_status == "skipped":
        raise _error(409, "sync_duplicate", "已有同步或回填任务正在执行，请稍后重试")
    run = db.get(MarketSyncRun, outcome.sync_run_id) if outcome.sync_run_id else None
    if run is None:
        raise _error(502, "sync_failed", outcome.error or "回填失败，请查看系统日志")
    if outcome.status == "failed":
        message = "回填失败，请查看同步审计日志"
    elif outcome.status == "partial":
        message = f"部分回填完成（{len(outcome.errors)} 个标的失败）"
    else:
        message = f"回填完成，写入 {outcome.bars_written} 条日线"
    return SyncNowResponse(message=message, sync=_sync_run_out(run))


@router.get("/system/notification-status", response_model=NotificationStatusResponse)
def get_notification_status(
    _auth: CurrentUser = Depends(require_auth),
) -> NotificationStatusResponse:
    """Secret-free Telegram channel status (token/chat id never returned)."""
    return NotificationStatusResponse(**notifications.notification_status())


@router.post("/system/notification-test", response_model=NotificationTestResponse)
def test_notification(
    _auth: CurrentUser = Depends(require_auth),
) -> NotificationTestResponse:
    """Send one test Telegram message (requires enabled + complete config)."""
    status = notifications.notification_status()
    if not status["enabled"]:
        raise _error(
            400, "notification_disabled", "Telegram 通知未启用（NOTIFY_TELEGRAM_ENABLED=false）"
        )
    if not status["telegram_configured"]:
        raise _error(
            503,
            "notification_not_configured",
            "Telegram 通知配置不完整（需 TELEGRAM_BOT_TOKEN 与 TELEGRAM_CHAT_ID）",
        )
    delivery = notifications.send_test_notification()
    if not delivery.sent:
        raise _error(
            502,
            "notification_failed",
            delivery.error or delivery.reason or "Telegram 测试通知发送失败",
        )
    return NotificationTestResponse(sent=True, message="测试通知已发送")


@router.get("/system/sync-runs", response_model=SyncRunListResponse)
def list_sync_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SyncRunListResponse:
    """Paginated sync/backfill audit history (newest first)."""
    total = db.execute(select(func.count()).select_from(MarketSyncRun)).scalar() or 0
    rows = (
        db.execute(
            select(MarketSyncRun).order_by(MarketSyncRun.id.desc()).limit(limit).offset(offset)
        )
        .scalars()
        .all()
    )
    return SyncRunListResponse(
        items=[_sync_run_out(r) for r in rows], total=total, limit=limit, offset=offset
    )
