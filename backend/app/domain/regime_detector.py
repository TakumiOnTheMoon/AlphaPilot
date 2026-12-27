"""A13: pure-Python Trend x Volatility market regime detector (stdlib only).

Bull/bear from price vs trend moving average + momentum; low/high volatility from rolling
volatility vs expanding historical median (no look-ahead). Research aid only.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Any

TRADING_DAYS_PER_YEAR = 252
REGIME_NAMES = ("bull_low_vol", "bull_high_vol", "bear_low_vol", "bear_high_vol")


def _finite(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def detect_market_regimes(
    dates: Sequence[str],
    prices: Sequence[float],
    *,
    trend_window: int = 60,
    vol_window: int = 20,
) -> dict[str, Any]:
    """Return per-day regimes, compressed segments and current regime summary."""
    n = len(dates)
    if n != len(prices):
        raise ValueError("dates 与 prices 长度必须一致")
    if trend_window < 2 or vol_window < 2:
        raise ValueError("trend_window / vol_window 必须 >= 2")
    min_days = max(trend_window, vol_window) + 2
    if n < min_days:
        return {
            "has_regime": False,
            "reason": f"交易日仅 {n} 天，至少需要 {min_days} 天以检测市场状态",
            "regimes": [],
            "segments": [],
            "current_regime": None,
            "counts": {},
        }
    vals = [_finite(v) for v in prices]
    returns = [0.0] + [
        (vals[t] - vals[t - 1]) / vals[t - 1] if vals[t - 1] > 0 else 0.0 for t in range(1, n)
    ]
    rolling_vols: list[float | None] = [None] * n
    for t in range(vol_window - 1, n):
        window = returns[t - vol_window + 1 : t + 1]
        rolling_vols[t] = (
            statistics.stdev(window) * math.sqrt(TRADING_DAYS_PER_YEAR) if len(window) >= 2 else 0.0
        )
    vol_history: list[float] = []
    regimes: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    counts = dict.fromkeys(REGIME_NAMES, 0)

    for t in range(n):
        ma = (
            sum(vals[t - trend_window + 1 : t + 1]) / trend_window
            if t >= trend_window - 1
            else None
        )
        momentum = (
            (vals[t] - vals[t - trend_window]) / vals[t - trend_window]
            if t >= trend_window and vals[t - trend_window] > 0
            else None
        )
        bull = bool(ma is not None and momentum is not None and vals[t] > ma and momentum > 0)
        vol = rolling_vols[t]
        if vol is not None:
            vol_history.append(vol)
        median_vol = statistics.median(vol_history) if vol_history else 0.0
        high_vol = bool(vol is not None and median_vol > 0 and vol > median_vol)
        regime = ("bull" if bull else "bear") + "_" + ("high_vol" if high_vol else "low_vol")
        counts[regime] += 1
        regimes.append(
            {
                "date": str(dates[t]),
                "regime": regime,
                "above_ma": ma is not None and vals[t] > ma,
                "momentum_pct": round(momentum * 100.0, 4) if momentum is not None else None,
                "annualized_vol_pct": round(vol * 100.0, 4) if vol is not None else None,
                "median_vol_pct": round(median_vol * 100.0, 4),
            }
        )
        if segments and segments[-1]["regime"] == regime:
            segments[-1]["end"] = str(dates[t])
            segments[-1]["days"] += 1
        else:
            segments.append(
                {
                    "regime": regime,
                    "start": str(dates[t]),
                    "end": str(dates[t]),
                    "days": 1,
                }
            )
    return {
        "has_regime": True,
        "reason": None,
        "regimes": regimes,
        "segments": segments,
        "current_regime": regimes[-1]["regime"],
        "counts": counts,
    }


def compute_regime_attribution(
    dates: Sequence[str],
    portfolio_returns: Sequence[float],
    regimes: Sequence[Mapping[str, Any]] | Sequence[str],
) -> dict[str, dict[str, Any]]:
    """Per-regime day count, share, cumulative/annualized return, Sharpe and max drawdown."""
    regime_by_date = {
        str(r["date"]): str(r["regime"])
        for r in regimes
        if isinstance(r, Mapping) and r.get("date") is not None and r.get("regime") is not None
    }
    # Fallback for bare string sequences aligned by index.
    if not regime_by_date and len(regimes) == len(dates):
        regime_by_date = {str(dates[i]): str(regimes[i]) for i in range(len(dates))}
    buckets: dict[str, list[float]] = {name: [] for name in REGIME_NAMES}
    for d, r in zip(dates, portfolio_returns, strict=False):
        name = regime_by_date.get(str(d))
        if name in buckets:
            buckets[name].append(_finite(r))
    total_days = sum(len(v) for v in buckets.values())
    out: dict[str, dict[str, Any]] = {}
    for name, rets in buckets.items():
        equity = 1.0
        peak = 1.0
        max_dd = 0.0
        for r in rets:
            equity *= 1.0 + r
            peak = max(peak, equity)
            if peak > 0:
                max_dd = max(max_dd, (peak - equity) / peak * 100.0)
        days = len(rets)
        cum = (equity - 1.0) * 100.0
        annual = (
            ((equity ** (TRADING_DAYS_PER_YEAR / days) - 1.0) * 100.0)
            if days > 0 and equity > 0
            else 0.0
        )
        sharpe = 0.0
        if days >= 2:
            mean = statistics.mean(rets)
            std = statistics.stdev(rets)
            if std > 1e-12:
                sharpe = round(mean / std * math.sqrt(TRADING_DAYS_PER_YEAR), 4)
        out[name] = {
            "days": days,
            "share_pct": round(days / total_days * 100.0, 2) if total_days else 0.0,
            "cumulative_return_pct": round(cum, 4),
            "annualized_return_pct": round(annual, 4),
            "sharpe_ratio": sharpe,
            "max_drawdown_pct": round(max_dd, 4),
        }
    return out
