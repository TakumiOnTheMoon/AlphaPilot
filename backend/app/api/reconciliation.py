"""Phase P: portfolio reconciliation report API (accounting identity check + export)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _to_event
from app.db.models import Account, LedgerTransaction, SecurityMaster
from app.domain.ledger import LedgerValidationError, replay_transactions
from app.domain.reconciliation import (
    RECONCILIATION_NOTE,
    ReconciliationPosition,
    compute_reconciliation,
)

router = APIRouter(tags=["portfolio"])


class ReconciliationPositionOut(BaseModel):
    security_id: int
    code: str
    name: str
    quantity: float
    avg_cost: float
    total_cost: float
    latest_close: float | None = None
    market_value: float | None = None
    unrealized_pnl: float | None = None


class ReconciliationResponse(BaseModel):
    data_source: str = "mock"
    cost_basis_method: str = "weighted_average"
    note: str = RECONCILIATION_NOTE
    as_of: date | None = None
    period_start: date | None = None
    period_end: date | None = None
    cash: float = 0.0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = None
    dividends: float = 0.0
    fees: float = 0.0
    invested_cost: float = 0.0
    left_side: float = 0.0
    right_side: float = 0.0
    difference: float = 0.0
    tolerance: float = 0.01
    is_balanced: bool = True
    unvalued_positions: list[str] = []
    positions: list[ReconciliationPositionOut] = []
    transaction_count: int = 0
    active_transaction_count: int = 0


def _money(value: float) -> float:
    return round(value, 2)


@router.get("/portfolio/reconciliation-report", response_model=ReconciliationResponse)
def portfolio_reconciliation_report(
    account_id: int | None = Query(default=None),
    as_of: date | None = Query(default=None, description="reconcile ledger facts up to this date"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> ReconciliationResponse:
    """Reconcile the ledger replay: realized + dividends + unrealized == cash + market value."""
    if account_id is not None and db.get(Account, account_id) is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"account {account_id} not found"}},
        )
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    if as_of is not None:
        cutoff = datetime.combine(as_of, time(23, 59, 59, 999999), tzinfo=UTC)
        stmt = stmt.where(LedgerTransaction.business_time <= cutoff)
    txs = (
        db.execute(stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id))
        .scalars()
        .all()
    )
    try:
        state = replay_transactions(_to_event(tx) for tx in txs)
    except LedgerValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "ledger_invalid", "message": str(exc)}},
        ) from exc

    positions: list[ReconciliationPosition] = []
    for pos in state.active_positions():
        sec = db.get(SecurityMaster, pos.security_id)
        if sec is None:
            continue
        bar = _close_bar(db, pos.security_id, as_of)
        latest_close = bar.close if bar is not None else None
        market_value = pos.quantity * latest_close if latest_close is not None else None
        unrealized = market_value - pos.total_cost if market_value is not None else None
        positions.append(
            ReconciliationPosition(
                security_id=sec.security_id,
                code=sec.code,
                name=sec.name,
                quantity=round(pos.quantity, 4),
                avg_cost=round(pos.avg_cost, 4),
                total_cost=_money(pos.total_cost),
                latest_close=latest_close,
                market_value=_money(market_value) if market_value is not None else None,
                unrealized_pnl=_money(unrealized) if unrealized is not None else None,
            )
        )

    opened_at = min((tx.business_time for tx in txs), default=None)
    report = compute_reconciliation(
        positions=positions,
        cash=state.cash_flow,
        realized_pnl=state.realized_pnl,
        dividends=state.dividends,
        fees=state.fees,
        total_cost=state.total_cost,
        invested_cost=state.invested_cost,
        transaction_count=state.transaction_count,
        active_transaction_count=state.active_transaction_count,
        opened_at=opened_at,
        closed_at=as_of or datetime.now(UTC).date(),
    )
    return ReconciliationResponse(
        as_of=as_of,
        period_start=report.period_start,
        period_end=report.period_end,
        cash=report.cash,
        total_market_value=report.total_market_value,
        total_cost=report.total_cost,
        realized_pnl=report.realized_pnl,
        unrealized_pnl=report.unrealized_pnl,
        dividends=report.dividends,
        fees=report.fees,
        invested_cost=report.invested_cost,
        left_side=report.left_side,
        right_side=report.right_side,
        difference=report.difference,
        tolerance=report.tolerance,
        is_balanced=report.is_balanced,
        unvalued_positions=report.unvalued_positions,
        positions=[
            ReconciliationPositionOut(
                security_id=p.security_id,
                code=p.code,
                name=p.name,
                quantity=p.quantity,
                avg_cost=p.avg_cost,
                total_cost=p.total_cost,
                latest_close=p.latest_close,
                market_value=p.market_value,
                unrealized_pnl=p.unrealized_pnl,
            )
            for p in report.positions
        ],
        transaction_count=report.transaction_count,
        active_transaction_count=report.active_transaction_count,
    )


def _close_bar(db: Session, security_id: int, as_of: date | None):
    """Latest trusted bar (optionally point-in-time as_of)."""
    if as_of is None:
        from app.api.ledger import _latest_bar

        return _latest_bar(db, security_id)
    from app.api.research import _latest_bar as _latest_bar_asof

    return _latest_bar_asof(
        db, security_id, as_of=datetime.combine(as_of, time(23, 59, 59), tzinfo=UTC)
    )
