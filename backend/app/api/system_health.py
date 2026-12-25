"""Phase V Stage 3: authenticated local database health check API (read-only)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.db.models import (
    AlertEvent,
    MarketBar,
    SecurityMaster,
    SyncJobRun,
    TradingCalendar,
)
from app.domain.data_health import HEALTH_NOTE, DataHealthInput, assess_data_health

router = APIRouter(tags=["system"])


class SystemDataHealthResponse(BaseModel):
    status: str
    stock_count: int
    bar_count: int
    earliest_trade_date: date | None = None
    latest_trade_date: date | None = None
    recent_window_days: int = 10
    missing_trading_days: int = 0
    missing_dates: list[date] = []
    sync_success_rate_7d: float | None = None
    sync_success_count_7d: int = 0
    sync_failed_count_7d: int = 0
    sync_skipped_count_7d: int = 0
    alert_hits_7d: int = 0
    reasons: list[str] = []
    as_of: datetime
    note: str = HEALTH_NOTE


@router.get("/system/data-health", response_model=SystemDataHealthResponse)
def system_data_health(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SystemDataHealthResponse:
    """Local DB coverage, missing trading days, 7d sync success rate and alert hits."""
    stock_count = (
        db.execute(
            select(func.count())
            .select_from(SecurityMaster)
            .where(SecurityMaster.security_type == "stock")
        ).scalar()
        or 0
    )
    bar_count = db.execute(select(func.count()).select_from(MarketBar)).scalar() or 0
    earliest, latest = db.execute(
        select(func.min(MarketBar.trade_date), func.max(MarketBar.trade_date))
    ).one()
    trusted_filter = (
        MarketBar.adjust_type == "none",
        MarketBar.is_conflict.is_(False),
        MarketBar.disclosed_at.is_not(None),
        MarketBar.quality_status == "ok",
    )
    trusted_dates = set(
        db.execute(select(MarketBar.trade_date).where(*trusted_filter).distinct()).scalars().all()
    )
    total_trusted = (
        db.execute(select(func.count()).select_from(MarketBar).where(*trusted_filter)).scalar() or 0
    )
    quality_ok_pct = round(total_trusted / bar_count * 100.0, 2) if bar_count > 0 else None

    if latest is not None:
        calendar_dates = set(
            db.execute(
                select(TradingCalendar.calendar_date)
                .where(
                    TradingCalendar.is_trading_day.is_(True),
                    TradingCalendar.calendar_date <= latest,
                )
                .order_by(TradingCalendar.calendar_date.desc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        expected = calendar_dates or set(sorted(trusted_dates)[-10:])
    else:
        expected = set()

    now = datetime.now(UTC)
    since = now - timedelta(days=7)
    sync_statuses = list(
        db.execute(select(SyncJobRun.status).where(SyncJobRun.started_at >= since)).scalars().all()
    )
    alert_hits = (
        db.execute(
            select(func.count()).select_from(AlertEvent).where(AlertEvent.triggered_at >= since)
        ).scalar()
        or 0
    )
    assessment = assess_data_health(
        DataHealthInput(
            stock_count=int(stock_count),
            bar_count=int(bar_count),
            earliest_trade_date=earliest,
            latest_trade_date=latest,
            expected_trading_days=sorted(expected),
            covered_trading_days=trusted_dates,
            sync_statuses_7d=sync_statuses,
            alert_hits_7d=int(alert_hits),
            quality_ok_pct=quality_ok_pct,
        )
    )
    return SystemDataHealthResponse(**assessment.__dict__, as_of=now)
