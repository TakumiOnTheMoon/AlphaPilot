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
    BackfillRequest,
    DataSourceResponse,
    SyncErrorOut,
    SyncNowResponse,
    SyncRunListResponse,
    SyncRunOut,
)
from app.core.config import get_settings
from app.db.models import MarketSyncRun
from app.providers.akshare import AKShareProvider
from app.providers.factory import get_market_data_provider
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
def get_data_source(db: Session = Depends(get_db)) -> DataSourceResponse:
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


@router.post("/system/sync-now", response_model=SyncNowResponse)
def sync_now(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SyncNowResponse:
    settings = get_settings()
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
