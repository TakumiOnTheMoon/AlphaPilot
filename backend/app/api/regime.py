"""F21: market regime analysis and defensive high-vol de-risking comparison API."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.portfolio_studio import load_aligned_data
from app.domain.equity_metrics import compute_equity_metrics
from app.domain.regime_detector import compute_regime_attribution, detect_market_regimes

router = APIRouter(tags=["research"])

REGIME_NOTE = (
    "市场状态基于趋势均线与扩展历史波动率中位数划分，高波降仓为确定性研究模拟；"
    "不构成投资建议，不写账本、不触发交易。"
)


class RegimeAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    trend_window: int = Field(default=60, ge=10, le=250)
    vol_window: int = Field(default=20, ge=5, le=120)
    high_vol_cash_ratio: float = Field(default=0.5, ge=0, le=0.95)


@router.post("/research/regime/analyze")
def regime_analyze(
    payload: RegimeAnalyzeRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Analyze Trend x Volatility regimes and compare high-vol de-risking."""
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    returns = [
        [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
        for row in close_matrix
    ]
    n = len(symbols)
    bench_returns = [sum(returns[i][t] for i in range(n)) / n for t in range(len(dates))]
    equity = 100000.0
    bench_prices: list[float] = []
    for r in bench_returns:
        equity *= 1.0 + r
        bench_prices.append(equity)
    detection = detect_market_regimes(
        dates, bench_prices, trend_window=payload.trend_window, vol_window=payload.vol_window
    )
    if not detection["has_regime"]:
        return {**detection, "notice": REGIME_NOTE}
    regimes = detection["regimes"]
    attribution = compute_regime_attribution(dates, bench_returns, regimes)
    exposure = [
        1.0 - payload.high_vol_cash_ratio if str(r["regime"]).endswith("high_vol") else 1.0
        for r in regimes
    ]
    defensive_returns = [exposure[t] * bench_returns[t] for t in range(len(dates))]
    raw_curve, def_curve = [], []
    raw_eq, def_eq = 100000.0, 100000.0
    for t in range(len(dates)):
        raw_eq *= 1.0 + bench_returns[t]
        def_eq *= 1.0 + defensive_returns[t]
        raw_curve.append(raw_eq)
        def_curve.append(def_eq)
    raw_m = compute_equity_metrics(raw_curve, initial_cash=100000.0)
    def_m = compute_equity_metrics(def_curve, initial_cash=100000.0)
    return {
        "has_regime": True,
        "reason": None,
        "symbols": symbols,
        "dates": dates,
        "segments": detection["segments"],
        "current_regime": detection["current_regime"],
        "counts": detection["counts"],
        "attribution_by_regime": attribution,
        "defensive_comparison": {
            "high_vol_cash_ratio": payload.high_vol_cash_ratio,
            "raw_curve": [round(v, 4) for v in raw_curve],
            "defensive_curve": [round(v, 4) for v in def_curve],
            "raw_metrics": raw_m,
            "defensive_metrics": def_m,
            "max_drawdown_improvement_pct": round(
                raw_m["max_drawdown_pct"] - def_m["max_drawdown_pct"], 4
            ),
            "return_delta_pct": round(def_m["total_return_pct"] - raw_m["total_return_pct"], 4),
        },
        "notice": REGIME_NOTE,
    }
