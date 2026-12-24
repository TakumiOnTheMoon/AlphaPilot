"""Phase Q Stage 2: security chart-data API (OHLCV + MA5/10/20/60 + personal markers).

Read-only over stored market bars and the append-only personal ledger; never writes the
ledger or exposes any trading action. Personal buy/sell markers are hidden for guests
when AUTH_REQUIRED=true (the chart itself remains available as public research data).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, get_db
from app.core.config import get_settings
from app.db.enums import TransactionType
from app.db.models import Account, LedgerTransaction, MarketBar, SecurityMaster
from app.domain.chart import (
    CHART_NOTICE,
    MA_WINDOWS,
    ChartBarInput,
    ChartTradeInput,
    align_trade_markers,
    build_chart_series,
    normalize_range_key,
)

router = APIRouter(tags=["research"])

MARKERS_HIDDEN_NOTE = "当前站点开启登录保护，登录后可查看个人买卖点标记；K 线与均线仍可公开查看。"


class ChartBarOut(BaseModel):
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    ma60: float | None = None
    source: str
    quality_status: str


class ChartMarkerOut(BaseModel):
    trade_date: date
    side: str = Field(pattern="^(B|S)$")
    price: float
    quantity: float
    tx_id: int
    account_id: int | None = None
    note: str | None = None


class ChartDataResponse(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    security_type: str
    range: str
    adjust_type: str = "none"
    data_source: str = "mock"
    start_date: date | None = None
    end_date: date | None = None
    ma_windows: list[int] = Field(default_factory=lambda: list(MA_WINDOWS))
    bars: list[ChartBarOut] = Field(default_factory=list)
    markers: list[ChartMarkerOut] = Field(default_factory=list)
    markers_visible: bool = True
    markers_note: str | None = None
    notice: str = CHART_NOTICE


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _marker_date(value) -> date:
    return value.date() if hasattr(value, "date") else value


@router.get("/securities/{security_id}/chart-data", response_model=ChartDataResponse)
def security_chart_data(
    security_id: int,
    range: str = Query(default="6m", description="1m|3m|6m|1y"),
    adjust_type: str = Query(default="none"),
    account_id: int | None = Query(
        default=None, ge=1, description="optional ledger account_id filter for personal markers"
    ),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ChartDataResponse:
    """OHLCV + MA5/10/20/60 + personal BUY/SELL markers for the selected range."""
    sec = db.get(SecurityMaster, security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {security_id} not found")
    try:
        range_key = normalize_range_key(range)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    if account_id is not None and db.get(Account, account_id) is None:
        raise _error(404, "not_found", f"account {account_id} not found")

    rows = (
        db.execute(
            select(MarketBar)
            .where(
                MarketBar.security_id == security_id,
                MarketBar.adjust_type == adjust_type,
                MarketBar.is_conflict.is_(False),
                MarketBar.disclosed_at.is_not(None),
            )
            .order_by(MarketBar.trade_date, MarketBar.id)
        )
        .scalars()
        .all()
    )
    # Keep the latest row per trade_date (idempotent ingestion never duplicates; defensive).
    by_date: dict[date, MarketBar] = {}
    for bar in rows:
        by_date[bar.trade_date] = bar
    bars_input = [
        ChartBarInput(
            trade_date=day,
            open=float(bar.open),
            high=float(bar.high),
            low=float(bar.low),
            close=float(bar.close),
            volume=float(bar.volume or 0.0),
            amount=float(bar.amount or 0.0),
            source=bar.source,
            quality_status=bar.quality_status,
        )
        for day, bar in sorted(by_date.items())
    ]
    series = build_chart_series(bars_input, range_key=range_key)

    show_markers = (not user.auth_required) or user.authenticated
    markers: list = []
    markers_note: str | None = None
    if not show_markers:
        markers_note = MARKERS_HIDDEN_NOTE
    elif series.bars:
        tx_stmt = (
            select(LedgerTransaction)
            .where(
                LedgerTransaction.security_id == security_id,
                LedgerTransaction.tx_type.in_(
                    [TransactionType.BUY.value, TransactionType.SELL.value]
                ),
            )
            .order_by(LedgerTransaction.business_time, LedgerTransaction.id)
        )
        if account_id is not None:
            tx_stmt = tx_stmt.where(LedgerTransaction.account_id == account_id)
        txs = db.execute(tx_stmt).scalars().all()
        reversed_ids = {
            int(v)
            for v in db.execute(
                select(LedgerTransaction.reverses_tx_id).where(
                    LedgerTransaction.tx_type == TransactionType.REVERSAL.value,
                    LedgerTransaction.reverses_tx_id.is_not(None),
                )
            )
            .scalars()
            .all()
            if v is not None
        }
        trades = [
            ChartTradeInput(
                tx_id=tx.id,
                trade_date=_marker_date(tx.business_time),
                side="B" if tx.tx_type == TransactionType.BUY.value else "S",
                price=float(tx.price or 0.0),
                quantity=float(tx.quantity or 0.0),
                account_id=tx.account_id,
                note=tx.note,
            )
            for tx in txs
            if tx.id not in reversed_ids
        ]
        markers = align_trade_markers(trades, series.bars)

    latest_source = series.bars[-1].source if series.bars else get_settings().market_data_provider
    return ChartDataResponse(
        security_id=sec.security_id,
        code=sec.code,
        exchange=sec.exchange,
        name=sec.name,
        security_type=sec.security_type,
        range=series.range_key,
        adjust_type=adjust_type,
        data_source=latest_source,
        start_date=series.start_date,
        end_date=series.end_date,
        ma_windows=list(series.ma_windows),
        bars=[
            ChartBarOut(
                trade_date=b.trade_date,
                open=b.open,
                high=b.high,
                low=b.low,
                close=b.close,
                volume=b.volume,
                amount=b.amount,
                ma5=b.moving_averages.get(5),
                ma10=b.moving_averages.get(10),
                ma20=b.moving_averages.get(20),
                ma60=b.moving_averages.get(60),
                source=b.source,
                quality_status=b.quality_status,
            )
            for b in series.bars
        ],
        markers=[
            ChartMarkerOut(
                trade_date=m.trade_date,
                side=m.side,
                price=m.price,
                quantity=m.quantity,
                tx_id=m.tx_id,
                account_id=m.account_id,
                note=m.note,
            )
            for m in markers
        ],
        markers_visible=show_markers,
        markers_note=markers_note,
        notice=CHART_NOTICE,
    )
