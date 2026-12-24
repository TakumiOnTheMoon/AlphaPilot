"""Phase R-3: correlation matrix API (portfolio holdings and public watchlist research).

Read-only arithmetic over stored normalized daily bars; no network, no ledger writes.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _to_event
from app.db.models import Account, LedgerTransaction, MarketBar, SecurityMaster
from app.domain.correlation import (
    MAX_CORRELATION_SYMBOLS,
    MIN_CORRELATION_SYMBOLS,
    CorrelationResult,
    CorrelationSeries,
    CorrelationSymbol,
    compute_correlation_matrix,
)
from app.domain.ledger import LedgerValidationError, replay_transactions

router = APIRouter(tags=["correlation"])

CORRELATION_NOTE = (
    "相关性矩阵基于已入库标准化日线的共同有效交易日对齐计算（Pearson 日收益率相关系数）；"
    "仅研究辅助，不构成投资建议，不联网、不写账本。"
)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


class CorrelationSymbolOut(BaseModel):
    security_id: int
    code: str | None = None
    name: str | None = None


class CorrelationPairOut(BaseModel):
    a_security_id: int
    b_security_id: int
    a_code: str | None = None
    b_code: str | None = None
    correlation: float


class CorrelationResponse(BaseModel):
    window: int
    symbols: list[CorrelationSymbolOut]
    matrix: list[list[float | None]]
    common_dates: int = 0
    returns_used: int = 0
    start_date: date | None = None
    end_date: date | None = None
    insufficient_data: bool = True
    high_correlation_pairs: list[CorrelationPairOut] = Field(default_factory=list)
    note: str = CORRELATION_NOTE


class MarketCorrelationRequest(BaseModel):
    symbols: list[int] = Field(min_length=2, max_length=15)
    window: int = Field(default=60, ge=2, le=500)


def _load_close_series(db: Session, securities: list[SecurityMaster]) -> list[CorrelationSeries]:
    ids = [sec.security_id for sec in securities]
    rows = db.execute(
        select(MarketBar.security_id, MarketBar.trade_date, MarketBar.close)
        .where(
            MarketBar.security_id.in_(ids),
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
            MarketBar.quality_status == "ok",
        )
        .order_by(MarketBar.security_id, MarketBar.trade_date, MarketBar.id)
    ).all()
    closes_by_sid: dict[int, dict[date, float]] = {sid: {} for sid in ids}
    for security_id, trade_date, close in rows:
        closes_by_sid[int(security_id)][trade_date] = float(close)
    return [
        CorrelationSeries(
            security_id=sec.security_id,
            code=sec.code,
            name=sec.name,
            closes_by_date=closes_by_sid.get(sec.security_id, {}),
        )
        for sec in securities
    ]


def _response_from_result(result: CorrelationResult) -> CorrelationResponse:
    return CorrelationResponse(
        window=result.window,
        symbols=[
            CorrelationSymbolOut(security_id=s.security_id, code=s.code, name=s.name)
            for s in result.symbols
        ],
        matrix=result.matrix,
        common_dates=result.common_dates,
        returns_used=result.returns_used,
        start_date=result.start_date,
        end_date=result.end_date,
        insufficient_data=result.insufficient_data,
        high_correlation_pairs=[
            CorrelationPairOut(
                a_security_id=pair.a_security_id,
                b_security_id=pair.b_security_id,
                a_code=pair.a_code,
                b_code=pair.b_code,
                correlation=pair.correlation,
            )
            for pair in result.high_correlation_pairs
        ],
        note=CORRELATION_NOTE,
    )


def _symbols_from_result(symbols: list[CorrelationSymbol]) -> list[CorrelationSymbolOut]:
    return [
        CorrelationSymbolOut(security_id=s.security_id, code=s.code, name=s.name) for s in symbols
    ]


def _active_security_ids(db: Session, account_id: int | None) -> list[int]:
    if account_id is not None and db.get(Account, account_id) is None:
        raise _error(404, "not_found", f"account {account_id} not found")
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
        raise _error(422, "ledger_invalid", str(exc)) from exc
    return sorted({pos.security_id for pos in state.active_positions()})


@router.get("/portfolio/correlation", response_model=CorrelationResponse)
def portfolio_correlation(
    account_id: int | None = Query(default=None, ge=1),
    window: int = Query(default=60, ge=2, le=500),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CorrelationResponse:
    """Correlation matrix over the current account's active holdings (read-only)."""
    active_ids = _active_security_ids(db, account_id)
    securities: list[SecurityMaster] = []
    for sid in active_ids:
        sec = db.get(SecurityMaster, sid)
        if sec is not None:
            securities.append(sec)
    if len(securities) < MIN_CORRELATION_SYMBOLS:
        return CorrelationResponse(
            window=window,
            symbols=[
                CorrelationSymbolOut(security_id=s.security_id, code=s.code, name=s.name)
                for s in securities
            ],
            matrix=[],
            insufficient_data=True,
            note=f"{CORRELATION_NOTE} 当前持仓不足 2 只标的，无法计算相关性矩阵。",
        )
    if len(securities) > MAX_CORRELATION_SYMBOLS:
        raise _error(
            422,
            "validation_error",
            f"持仓标的超过 {MAX_CORRELATION_SYMBOLS} 只，请缩减到 {MAX_CORRELATION_SYMBOLS} 只以内",
        )
    result = compute_correlation_matrix(_load_close_series(db, securities), window=window)
    return _response_from_result(result)


@router.post("/market/correlation", response_model=CorrelationResponse)
def market_correlation(
    payload: MarketCorrelationRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CorrelationResponse:
    """Public read-only correlation matrix for an explicit symbol list (2~15)."""
    ids = list(dict.fromkeys(payload.symbols))
    if not (MIN_CORRELATION_SYMBOLS <= len(ids) <= MAX_CORRELATION_SYMBOLS):
        raise _error(
            422,
            "validation_error",
            f"相关性矩阵标的数量必须在 {MIN_CORRELATION_SYMBOLS}~{MAX_CORRELATION_SYMBOLS} 之间（不可重复）",
        )
    securities: list[SecurityMaster] = []
    for sid in ids:
        sec = db.get(SecurityMaster, sid)
        if sec is None:
            raise _error(404, "not_found", f"security {sid} not found")
        securities.append(sec)
    result = compute_correlation_matrix(_load_close_series(db, securities), window=payload.window)
    return _response_from_result(result)
