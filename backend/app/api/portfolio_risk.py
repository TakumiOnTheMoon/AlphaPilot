"""Phase P: portfolio risk check API (monthly return matrix, concentration, drawdown)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _to_event
from app.api.portfolio import _closes_by_security
from app.db.models import Account, LedgerTransaction, SecurityMaster
from app.domain.ledger import LedgerValidationError, replay_transactions
from app.domain.market_rules import detect_board_type, detect_st
from app.domain.portfolio import build_portfolio_equity_series
from app.domain.portfolio_risk import RISK_NOTE, RiskPosition, compute_portfolio_risk

router = APIRouter(tags=["portfolio"])


class RiskPositionOut(BaseModel):
    security_id: int
    code: str
    name: str
    board_type: str
    industry: str | None = None
    is_st: bool = False
    quantity: float
    total_cost: float
    market_value: float | None = None
    weight_pct: float | None = None


class MonthlyReturnOut(BaseModel):
    year: int
    month: int
    return_pct: float
    start_equity: float
    end_equity: float


class DrawdownOut(BaseModel):
    current_drawdown_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    max_drawdown_start: date | None = None
    max_drawdown_trough: date | None = None
    recovery_days: int | None = None
    recovered: bool = False


class RiskHintOut(BaseModel):
    code: str
    level: str
    message: str


class PortfolioRiskResponse(BaseModel):
    data_source: str = "mock"
    note: str = RISK_NOTE
    as_of: date | None = None
    position_count: int = 0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    cash: float = 0.0
    cash_share_pct: float | None = None
    invested_share_pct: float | None = None
    cr1_pct: float = 0.0
    cr3_pct: float = 0.0
    cr5_pct: float = 0.0
    hhi: float | None = None
    top_positions: list[RiskPositionOut] = []
    monthly_returns: list[MonthlyReturnOut] = []
    drawdown: DrawdownOut = DrawdownOut()
    hints: list[RiskHintOut] = []


@router.get("/portfolio/risk-report", response_model=PortfolioRiskResponse)
def portfolio_risk_report(
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioRiskResponse:
    """Derive positions + equity series from the ledger and compute the risk report."""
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
        state = replay_transactions(_to_event(tx) for tx in txs)
    except LedgerValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "ledger_invalid", "message": str(exc)}},
        ) from exc

    events = [_to_event(tx) for tx in txs]
    security_ids = sorted({e.security_id for e in events if e.security_id is not None})
    closes = _closes_by_security(db, security_ids, None)
    all_dates = sorted({d for series in closes.values() for d, _ in series})
    equity_series = build_portfolio_equity_series(events, closes, all_dates)

    positions: list[RiskPosition] = []
    for pos in state.active_positions():
        sec = db.get(SecurityMaster, pos.security_id)
        if sec is None:
            continue
        series = closes.get(pos.security_id, [])
        latest_close = series[-1][1] if series else None
        market_value = pos.quantity * latest_close if latest_close is not None else None
        positions.append(
            RiskPosition(
                security_id=sec.security_id,
                code=sec.code,
                name=sec.name,
                quantity=pos.quantity,
                total_cost=pos.total_cost,
                market_value=market_value,
                industry=sec.industry,
                is_st=detect_st(sec.name),
                board_type=detect_board_type(sec.code or ""),
            )
        )

    result = compute_portfolio_risk(
        positions,
        cash=state.cash_flow,
        equity_series=equity_series,
        invested_cost=state.invested_cost,
    )
    total_mv = result.total_market_value

    def _weight(p: RiskPosition) -> float | None:
        if p.market_value is None or total_mv <= 1e-9:
            return None
        return round(p.market_value / total_mv * 100, 2)

    return PortfolioRiskResponse(
        as_of=equity_series[-1][0] if equity_series else None,
        position_count=result.position_count,
        total_market_value=result.total_market_value,
        total_cost=result.total_cost,
        cash=result.cash,
        cash_share_pct=result.cash_share_pct,
        invested_share_pct=result.invested_share_pct,
        cr1_pct=result.cr1_pct,
        cr3_pct=result.cr3_pct,
        cr5_pct=result.cr5_pct,
        hhi=result.hhi,
        top_positions=[
            RiskPositionOut(
                security_id=p.security_id,
                code=p.code,
                name=p.name,
                board_type=p.board_type,
                industry=p.industry,
                is_st=p.is_st,
                quantity=round(p.quantity, 4),
                total_cost=round(p.total_cost, 2),
                market_value=round(p.market_value, 2) if p.market_value is not None else None,
                weight_pct=_weight(p),
            )
            for p in result.top_positions
        ],
        monthly_returns=[
            MonthlyReturnOut(
                year=m.year,
                month=m.month,
                return_pct=m.return_pct,
                start_equity=m.start_equity,
                end_equity=m.end_equity,
            )
            for m in result.monthly_returns
        ],
        drawdown=DrawdownOut(
            current_drawdown_pct=result.drawdown.current_drawdown_pct,
            max_drawdown_pct=result.drawdown.max_drawdown_pct,
            max_drawdown_start=result.drawdown.max_drawdown_start,
            max_drawdown_trough=result.drawdown.max_drawdown_trough,
            recovery_days=result.drawdown.recovery_days,
            recovered=result.drawdown.recovered,
        ),
        hints=[RiskHintOut(code=h.code, level=h.level, message=h.message) for h in result.hints],
    )
