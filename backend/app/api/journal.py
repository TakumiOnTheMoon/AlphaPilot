"""Phase O: portfolio journal statistics API (FIFO closed-trade stats, derived, read-only)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _to_event
from app.db.models import Account, LedgerTransaction, SecurityMaster
from app.domain.journal import JOURNAL_NOTE, MODE_LABELS, compute_journal_stats, range_start
from app.domain.ledger import LedgerValidationError
from app.domain.trade_review import TRADE_REVIEW_NOTE, compute_trade_review

router = APIRouter(tags=["portfolio"])


class JournalTradeOut(BaseModel):
    security_id: int
    code: str | None = None
    name: str | None = None
    open_time: datetime
    close_time: datetime
    quantity: float
    entry_price: float
    exit_price: float
    pnl: float
    fees: float
    holding_days: int
    return_pct: float


class JournalStatsResponse(BaseModel):
    data_source: str = "mock"
    cost_basis_method: str = "fifo"
    range: str = "ALL"
    range_label: str = "全部"
    note: str = JOURNAL_NOTE
    closed_trade_count: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate_pct: float | None = None
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_loss_ratio: float | None = None
    avg_holding_days: float | None = None
    max_win: float = 0.0
    max_loss: float = 0.0
    realized_pnl: float = 0.0
    total_fees: float = 0.0
    dividends: float = 0.0
    invested_cost: float = 0.0
    buy_turnover: float = 0.0
    sell_turnover: float = 0.0
    turnover_ratio: float | None = None
    fee_ratio_pct: float | None = None
    open_position_count: int = 0
    trades: list[JournalTradeOut] = []
    available_ranges: list[str] = ["ALL", "1M", "3M", "6M", "YTD", "1Y"]


def _money(value: float) -> float:
    return round(value, 2)


@router.get("/portfolio/journal-stats", response_model=JournalStatsResponse)
def portfolio_journal_stats(
    account_id: int | None = Query(default=None),
    range: str = Query(default="ALL", description="ALL|1M|3M|6M|YTD|1Y"),
    trade_limit: int = Query(default=50, ge=0, le=200),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> JournalStatsResponse:
    """FIFO closed-trade journal stats derived from the append-only ledger facts."""
    if account_id is not None and db.get(Account, account_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"account {account_id} not found"}},
        )
    key = (range or "ALL").upper()
    if key not in MODE_LABELS:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {"code": "validation_error", "message": f"unsupported range: {range}"}
            },
        )
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    txs = (
        db.execute(stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id))
        .scalars()
        .all()
    )
    try:
        stats = compute_journal_stats(
            (_to_event(tx) for tx in txs), since=range_start(key, now=datetime.now(UTC))
        )
    except LedgerValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "ledger_invalid", "message": str(exc)}},
        ) from exc

    trades = stats.trades[:trade_limit]
    names: dict[int, tuple[str | None, str | None]] = {}
    sids = {t.security_id for t in trades}
    if sids:
        for sec in db.execute(
            select(SecurityMaster).where(SecurityMaster.security_id.in_(sids))
        ).scalars():
            names[sec.security_id] = (sec.code, sec.name)

    return JournalStatsResponse(
        range=key,
        range_label=MODE_LABELS[key],
        closed_trade_count=stats.closed_trade_count,
        winning_trades=stats.winning_trades,
        losing_trades=stats.losing_trades,
        win_rate_pct=stats.win_rate_pct,
        avg_win=_money(stats.avg_win),
        avg_loss=_money(stats.avg_loss),
        profit_loss_ratio=stats.profit_loss_ratio,
        avg_holding_days=stats.avg_holding_days,
        max_win=_money(stats.max_win),
        max_loss=_money(stats.max_loss),
        realized_pnl=_money(stats.realized_pnl),
        total_fees=_money(stats.total_fees),
        dividends=_money(stats.dividends),
        invested_cost=_money(stats.invested_cost),
        buy_turnover=_money(stats.buy_turnover),
        sell_turnover=_money(stats.sell_turnover),
        turnover_ratio=stats.turnover_ratio,
        fee_ratio_pct=stats.fee_ratio_pct,
        open_position_count=stats.open_position_count,
        trades=[
            JournalTradeOut(
                security_id=t.security_id,
                code=names.get(t.security_id, (None, None))[0],
                name=names.get(t.security_id, (None, None))[1],
                open_time=t.open_time,
                close_time=t.close_time,
                quantity=round(t.quantity, 4),
                entry_price=_money(t.entry_price),
                exit_price=_money(t.exit_price),
                pnl=_money(t.pnl),
                fees=_money(t.fees),
                holding_days=t.holding_days,
                return_pct=t.return_pct,
            )
            for t in trades
        ],
    )


# ---- Phase V Stage 1: deep trade review (FIFO closed trades, read-only) ----


class TradeReviewRowOut(BaseModel):
    trade_count: int = 0
    win_count: int = 0
    loss_count: int = 0
    win_rate_pct: float | None = None
    net_pnl: float = 0.0
    avg_pnl: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_loss_ratio: float | None = None
    max_win: float = 0.0
    max_loss: float = 0.0
    avg_holding_days: float | None = None


class TradeReviewMonthOut(TradeReviewRowOut):
    month: str


class TradeReviewBucketOut(TradeReviewRowOut):
    label: str
    min_days: int
    max_days: int | None = None


class TradeReviewResponse(BaseModel):
    data_source: str = "mock"
    cost_basis_method: str = "fifo"
    account_id: int | None = None
    closed_trade_count: int = 0
    realized_pnl: float = 0.0
    win_rate_pct: float | None = None
    avg_holding_days: float | None = None
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_loss_ratio: float | None = None
    max_win: float = 0.0
    max_loss: float = 0.0
    monthly: list[TradeReviewMonthOut] = []
    holding_buckets: list[TradeReviewBucketOut] = []
    note: str = TRADE_REVIEW_NOTE


@router.get("/portfolio/trade-review", response_model=TradeReviewResponse)
def portfolio_trade_review(
    account_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> TradeReviewResponse:
    """Deep PnL review grouped by month and holding-day bucket (read-only)."""
    if account_id is not None and db.get(Account, account_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"account {account_id} not found"}},
        )
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    txs = (
        db.execute(stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id))
        .scalars()
        .all()
    )
    try:
        stats = compute_journal_stats(_to_event(tx) for tx in txs)
    except LedgerValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "ledger_invalid", "message": str(exc)}},
        ) from exc
    review = compute_trade_review(stats.trades)
    monthly = [TradeReviewMonthOut(**row) for row in review["monthly"]]
    buckets = [TradeReviewBucketOut(**row) for row in review["holding_buckets"]]
    scalar_fields = {k: v for k, v in review.items() if k not in {"monthly", "holding_buckets"}}
    return TradeReviewResponse(
        account_id=account_id,
        **scalar_fields,
        monthly=monthly,
        holding_buckets=buckets,
    )
