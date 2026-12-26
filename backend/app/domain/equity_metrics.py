"""A08: shared pure-function equity metrics and drawdown period extraction.

Consumes either a plain sequence of equity values or the backtest engine's curve dicts
(``[{"date": "YYYY-MM-DD", "equity": float, ...}, ...]``). Standard library only; safe on
flat, monotonic, short or empty series.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.backtest import TRADING_DAYS_PER_YEAR, compute_sharpe_ratio

EPS = 1e-9


def _to_values(curve: Sequence[Any]) -> list[float]:
    values: list[float] = []
    for point in curve:
        raw = point.get("equity") if isinstance(point, Mapping) else point
        if raw is None:
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(val) and val > 0:
            values.append(val)
    return values


def compute_equity_metrics(
    curve: Sequence[Any],
    *,
    initial_cash: float | None = None,
    risk_free_rate: float = 0.02,
) -> dict[str, Any]:
    """Compute total/annualized return, Sharpe, max drawdown and annualized volatility."""
    values = _to_values(curve)
    initial = float(initial_cash) if initial_cash is not None else (values[0] if values else 0.0)
    if not values or initial <= EPS:
        return {
            "total_return_pct": 0.0,
            "annualized_return_pct": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown_pct": 0.0,
            "annualized_volatility_pct": 0.0,
            "final_equity": round(initial, 2),
            "bar_count": 0,
        }
    peak = 0.0
    max_dd = 0.0
    for eq in values:
        peak = max(peak, eq)
        if peak > EPS:
            max_dd = max(max_dd, (peak - eq) / peak * 100.0)
    final = values[-1]
    total_return = (final - initial) / initial * 100.0
    n = len(values)
    annualized = (
        ((final / initial) ** (TRADING_DAYS_PER_YEAR / n) - 1.0) * 100.0 if final > 0 else 0.0
    )
    returns = [
        (cur - prev) / prev for prev, cur in zip(values, values[1:], strict=False) if prev > EPS
    ]
    volatility = (
        statistics.stdev(returns) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
        if len(returns) >= 2
        else 0.0
    )
    return {
        "total_return_pct": round(total_return, 2),
        "annualized_return_pct": round(annualized, 2),
        "sharpe_ratio": compute_sharpe_ratio(values, risk_free_rate=risk_free_rate),
        "max_drawdown_pct": round(max_dd, 2),
        "annualized_volatility_pct": round(volatility, 4),
        "final_equity": round(final, 2),
        "bar_count": n,
    }


def _days_between(start: str, end: str) -> int:
    from datetime import date

    try:
        return max(0, (date.fromisoformat(end) - date.fromisoformat(start)).days)
    except ValueError:
        return 0


def extract_drawdown_periods(
    dates: Sequence[str], curve: Sequence[Any], *, top_n: int = 3
) -> list[dict[str, Any]]:
    """Extract top-N drawdown episodes with start/trough/recovery dates and depths."""
    values = _to_values(curve)
    points = [(str(d), v) for d, v in zip(dates, values, strict=False) if d is not None]
    if len(points) < 2 or top_n <= 0:
        return []
    peak_value = points[0][1]
    peak_date = points[0][0]
    in_drawdown = False
    trough_value = peak_value
    trough_date = peak_date
    episodes: list[dict[str, Any]] = []

    def _append(recovery_date: str | None) -> None:
        if peak_value <= EPS:
            return
        depth = (peak_value - trough_value) / peak_value * 100.0
        if depth <= EPS:
            return
        end_date = recovery_date or points[-1][0]
        recovered = recovery_date is not None
        episodes.append(
            {
                "start_date": peak_date,
                "trough_date": trough_date,
                "recovery_date": recovery_date,
                "depth_pct": round(depth, 2),
                "duration_days": _days_between(peak_date, trough_date),
                "recovery_days": _days_between(trough_date, end_date),
                "status": "recovered" if recovered else "recovering",
            }
        )

    for day, value in points[1:]:
        if not in_drawdown:
            if value < peak_value - EPS:
                in_drawdown = True
                trough_value = value
                trough_date = day
            elif value > peak_value:
                peak_value = value
                peak_date = day
            continue
        if value < trough_value:
            trough_value = value
            trough_date = day
        if value >= peak_value - EPS:
            _append(day)
            in_drawdown = False
            peak_value = value
            peak_date = day
    if in_drawdown:
        _append(None)
    episodes.sort(key=lambda ep: (-ep["depth_pct"], ep["start_date"], ep["trough_date"]))
    return episodes[:top_n]
