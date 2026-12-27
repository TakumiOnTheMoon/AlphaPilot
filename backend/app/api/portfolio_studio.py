"""F16-F18: multi-asset rebalance backtest, walk-forward, stress & exports (read-only)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.research import _trusted_analytics_bars
from app.db.models import SecurityMaster
from app.domain.portfolio_backtest import (
    ALLOCATION_METHODS,
    REBALANCE_FREQUENCIES,
    run_portfolio_rebalance_backtest,
    run_portfolio_walk_forward,
)
from app.domain.portfolio_optimizer import custom_weights as validate_custom_weights
from app.services.batch_guards import enforce_batch_limit

router = APIRouter(tags=["portfolio"])

MIN_COMMON_DAYS = 20
PORTFOLIO_NOTE = (
    "组合工作室为纯研究模拟：基于已入库可信日线，严格以调仓日前一日数据求解目标权重，"
    "不构成投资建议，不写账本、不触发交易。"
)


def _error(
    status: int, code: str, message: str, detail: dict[str, Any] | None = None
) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error": {"code": code, "message": message, "detail": detail or {}}},
    )


class PortfolioBacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    rebalance_freq: str = Field(
        default="monthly", pattern="^(daily|weekly|monthly|quarterly|buy_and_hold)$"
    )
    allocation_method: str = Field(default="equal_weight")
    lookback_days: int = Field(default=60, ge=2, le=500)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    initial_capital: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    custom_weights: dict[str, float] | None = None
    shrinkage: float = Field(default=0.1, ge=0, le=1)


def load_aligned_data(
    db: Session,
    symbols: list[int],
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[list[str], list[list[float]], list[str]]:
    """Return (common_dates, N×T close matrix, symbols) for the requested assets."""
    ids = enforce_batch_limit(
        list(dict.fromkeys(symbols)), name="symbols", min_items=2, max_items=20
    )
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(ids)))
        .scalars()
        .all()
    }
    missing = [i for i in ids if i not in secs]
    if missing:
        raise _error(422, "unknown_symbols", f"标的不存在: {missing}")
    maps: list[dict[str, float]] = []
    for sid in ids:
        bars = [
            b
            for b in _trusted_analytics_bars(db, sid)
            if (start_date is None or b.trade_date >= start_date)
            and (end_date is None or b.trade_date <= end_date)
        ]
        maps.append({b.trade_date.isoformat(): float(b.close) for b in bars})
    common = sorted(set.intersection(*(set(m) for m in maps))) if maps else []
    if len(common) < MIN_COMMON_DAYS:
        raise _error(
            422,
            "insufficient_common_days",
            f"共同有效交易日仅 {len(common)} 天（需 ≥ {MIN_COMMON_DAYS} 天）",
            {"required": MIN_COMMON_DAYS, "received": len(common)},
        )
    close_matrix = [[m[d] for d in common] for m in maps]
    return common, close_matrix, [str(sid) for sid in ids]


@router.post("/portfolio/backtest")
def portfolio_backtest(
    payload: PortfolioBacktestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Multi-asset drift-and-rebalance backtest with strict historical weight solving."""
    if payload.allocation_method not in ALLOCATION_METHODS:
        raise _error(422, "validation_error", f"不支持的权重优化方法: {payload.allocation_method}")
    if payload.rebalance_freq not in REBALANCE_FREQUENCIES:
        raise _error(422, "validation_error", f"不支持的再平衡频率: {payload.rebalance_freq}")
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    if payload.max_weight < 1.0 / len(symbols) - 1e-9:
        raise _error(422, "validation_error", "max_weight 必须 >= 1/N")
    if payload.allocation_method == "custom_weights":
        try:
            validate_custom_weights(symbols, payload.custom_weights or {})
        except ValueError as exc:
            raise _error(422, "validation_error", str(exc)) from exc
    try:
        result = run_portfolio_rebalance_backtest(
            dates,
            close_matrix,
            symbols,
            rebalance_freq=payload.rebalance_freq,
            allocation_method=payload.allocation_method,
            lookback_days=payload.lookback_days,
            max_weight=payload.max_weight,
            initial_capital=payload.initial_capital,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
            custom_weights_map=payload.custom_weights,
            shrinkage=payload.shrinkage,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return {**result, "notice": PORTFOLIO_NOTE}


class PortfolioWalkForwardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    train_days: int = Field(default=90, ge=30, le=500)
    test_days: int = Field(default=30, ge=10, le=250)
    allocation_method: str = Field(default="inverse_vol")
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    initial_capital: float = Field(default=100000.0, gt=0, le=100000000.0)
    shrinkage: float = Field(default=0.1, ge=0, le=1)


@router.post("/portfolio/walk-forward")
def portfolio_walk_forward(
    payload: PortfolioWalkForwardRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Rolling out-of-sample optimizer validation (read-only)."""
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    try:
        return run_portfolio_walk_forward(
            dates,
            close_matrix,
            symbols,
            train_days=payload.train_days,
            test_days=payload.test_days,
            allocation_method=payload.allocation_method,
            max_weight=payload.max_weight,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
            initial_capital=payload.initial_capital,
            shrinkage=payload.shrinkage,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
