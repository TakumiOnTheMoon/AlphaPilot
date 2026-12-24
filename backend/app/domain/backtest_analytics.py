"""Phase R-2: pure-function backtest diagnostics (returns distribution, rolling metrics, drawdowns).

All functions consume the equity curve shape already emitted by the backtest engine
(``[{"date": "YYYY-MM-DD", "equity": float, ...}, ...]``) and are deterministic with no I/O.
Insufficient data safely returns empty arrays / zero values; never raises on short series.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date as date_cls
from typing import Any

TRADING_DAYS_PER_YEAR = 252
EPS = 1e-9


@dataclass(frozen=True)
class ReturnBucket:
    lower_pct: float
    upper_pct: float
    count: int


@dataclass
class ReturnDistribution:
    mean_pct: float = 0.0
    median_pct: float = 0.0
    skewness: float = 0.0
    var_95_pct: float = 0.0
    std_pct: float = 0.0
    sample_size: int = 0
    histogram: list[ReturnBucket] = field(default_factory=list)


@dataclass(frozen=True)
class RollingMetricPoint:
    date: str
    sharpe: float
    annualized_volatility_pct: float


@dataclass(frozen=True)
class DrawdownPeriod:
    depth_pct: float
    start_date: str
    trough_date: str
    recovery_date: str | None = None
    recovery_days: int = 0
    recovered: bool = False


@dataclass
class BacktestAnalytics:
    return_distribution: ReturnDistribution
    rolling: list[RollingMetricPoint] = field(default_factory=list)
    top_drawdowns: list[DrawdownPeriod] = field(default_factory=list)
    rolling_window: int = 60
    # Phase S: capital efficiency & fee drag diagnostics.
    average_position_utilization_pct: float | None = None
    idle_cash_ratio_pct: float | None = None
    total_fees: float = 0.0
    fee_drag_ratio_pct: float = 0.0
    fee_drag_ratio_of_gain_pct: float | None = None
    annualized_volatility_pct: float = 0.0


def _curve_points(equity_curve: Sequence[Mapping[str, Any]]) -> list[tuple[str, float]]:
    points: list[tuple[str, float]] = []
    for point in equity_curve:
        raw_date = point.get("date")
        raw_equity = point.get("equity")
        if raw_date is None or raw_equity is None:
            continue
        try:
            equity = float(raw_equity)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(equity):
            continue
        points.append((str(raw_date), equity))
    return points


def equity_returns_pct(equity_curve: Sequence[Mapping[str, Any]]) -> list[float]:
    """Daily simple returns in percent between consecutive curve points."""
    points = _curve_points(equity_curve)
    returns: list[float] = []
    for (_, prev), (_, cur) in zip(points, points[1:], strict=False):
        if prev > 0:
            returns.append((cur - prev) / prev * 100.0)
    return returns


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = q * (len(sorted_values) - 1)
    lower = math.floor(pos)
    upper = math.ceil(pos)
    if lower == upper:
        return sorted_values[lower]
    frac = pos - lower
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * frac


def compute_return_distribution(
    equity_curve: Sequence[Mapping[str, Any]], *, bins: int = 10
) -> ReturnDistribution:
    """Daily return histogram + mean/median/skewness/std and 95% daily VaR (5th percentile)."""
    returns = equity_returns_pct(equity_curve)
    if not returns:
        return ReturnDistribution()
    n = len(returns)
    mean = sum(returns) / n
    median = statistics.median(returns)
    std = statistics.stdev(returns) if n >= 2 else 0.0
    skewness = 0.0
    if n >= 3 and std > EPS:
        skewness = n / ((n - 1) * (n - 2)) * sum(((value - mean) / std) ** 3 for value in returns)
    var_95 = _percentile(sorted(returns), 0.05)
    bin_count = max(1, int(bins))
    lo = min(returns)
    hi = max(returns)
    histogram: list[ReturnBucket] = []
    if hi - lo <= EPS:
        histogram.append(ReturnBucket(lower_pct=round(lo, 4), upper_pct=round(hi, 4), count=n))
    else:
        width = (hi - lo) / bin_count
        counts = [0] * bin_count
        for value in returns:
            idx = int((value - lo) / width)
            idx = min(max(idx, 0), bin_count - 1)
            counts[idx] += 1
        for idx, count in enumerate(counts):
            lower = lo + width * idx
            upper = hi if idx == bin_count - 1 else lo + width * (idx + 1)
            histogram.append(
                ReturnBucket(lower_pct=round(lower, 4), upper_pct=round(upper, 4), count=count)
            )
    return ReturnDistribution(
        mean_pct=round(mean, 4),
        median_pct=round(median, 4),
        skewness=round(skewness, 4),
        var_95_pct=round(var_95, 4),
        std_pct=round(std, 4),
        sample_size=n,
        histogram=histogram,
    )


def compute_rolling_metrics(
    equity_curve: Sequence[Mapping[str, Any]],
    *,
    window: int = 60,
    risk_free_rate: float = 0.02,
) -> list[RollingMetricPoint]:
    """Rolling annualized Sharpe + annualized volatility; empty when data is insufficient."""
    if risk_free_rate < 0:
        raise ValueError("risk_free_rate 不能为负")
    if window < 2:
        raise ValueError("window 必须 >= 2")
    points = _curve_points(equity_curve)
    dated_returns: list[tuple[str, float]] = []
    for (_, prev), (date, cur) in zip(points, points[1:], strict=False):
        if prev > 0:
            dated_returns.append((date, (cur - prev) / prev))
    if len(dated_returns) < window:
        return []
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    out: list[RollingMetricPoint] = []
    for end in range(window - 1, len(dated_returns)):
        chunk = [value for _, value in dated_returns[end - window + 1 : end + 1]]
        mean = sum(chunk) / len(chunk)
        stdev = statistics.stdev(chunk) if len(chunk) >= 2 else 0.0
        if stdev <= EPS:
            sharpe = 0.0
            volatility = 0.0
        else:
            sharpe = (mean - daily_rf) / stdev * math.sqrt(TRADING_DAYS_PER_YEAR)
            volatility = stdev * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
        out.append(
            RollingMetricPoint(
                date=dated_returns[end][0],
                sharpe=round(sharpe, 4),
                annualized_volatility_pct=round(volatility, 4),
            )
        )
    return out


def compute_top_drawdowns(
    equity_curve: Sequence[Mapping[str, Any]], *, top_n: int = 3
) -> list[DrawdownPeriod]:
    """Top drawdown episodes: peak -> trough depth, dates, recovery date/days."""
    points = _curve_points(equity_curve)
    if len(points) < 2:
        return []
    peak_value = points[0][1]
    peak_date = points[0][0]
    in_drawdown = False
    trough_value = peak_value
    trough_date = peak_date
    episodes: list[DrawdownPeriod] = []

    def _append_episode(recovery_date: str | None) -> None:
        if peak_value <= EPS:
            return
        depth = (peak_value - trough_value) / peak_value * 100.0
        if depth <= EPS:
            return
        end_date = recovery_date or points[-1][0]
        recovery_days = _days_between(trough_date, end_date)
        episodes.append(
            DrawdownPeriod(
                depth_pct=round(depth, 2),
                start_date=peak_date,
                trough_date=trough_date,
                recovery_date=recovery_date,
                recovery_days=recovery_days,
                recovered=recovery_date is not None,
            )
        )

    for date, value in points[1:]:
        if not in_drawdown:
            if value < peak_value - EPS:
                in_drawdown = True
                trough_value = value
                trough_date = date
            elif value > peak_value:
                peak_value = value
                peak_date = date
            continue
        if value < trough_value:
            trough_value = value
            trough_date = date
        if value >= peak_value - EPS:
            _append_episode(date)
            in_drawdown = False
            if value > peak_value:
                peak_value = value
                peak_date = date
    if in_drawdown:
        _append_episode(None)

    episodes.sort(key=lambda ep: (-ep.depth_pct, ep.start_date, ep.trough_date))
    return episodes[: max(0, int(top_n))]


def _days_between(start: str, end: str) -> int:
    try:
        return max(0, (date_cls.fromisoformat(end) - date_cls.fromisoformat(start)).days)
    except ValueError:
        return 0


def _trade_fee(trade: Any) -> float:
    if isinstance(trade, Mapping):
        raw = trade.get("fee", 0.0)
    else:
        raw = getattr(trade, "fee", 0.0)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def _trade_gross(trade: Any) -> float:
    if isinstance(trade, Mapping):
        raw = trade.get("gross", 0.0)
    else:
        raw = getattr(trade, "gross", 0.0)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return abs(value) if math.isfinite(value) else 0.0


def compute_position_utilization(
    equity_curve: Sequence[Mapping[str, Any]],
) -> tuple[float | None, float | None]:
    """Average invested ratio (%) from curve points that expose cash/position/close.

    Returns ``(average_position_utilization_pct, idle_cash_ratio_pct)``; both ``None`` when the
    curve has no cash/position fields (e.g. legacy combined portfolio curves).
    """
    ratios: list[float] = []
    for point in equity_curve:
        equity_raw = point.get("equity")
        if equity_raw is None:
            continue
        try:
            equity = float(equity_raw)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(equity) or equity <= EPS:
            continue
        invested: float | None = None
        cash_raw = point.get("cash")
        if cash_raw is not None:
            try:
                cash = float(cash_raw)
            except (TypeError, ValueError):
                cash = 0.0
            if math.isfinite(cash):
                invested = equity - cash
        if invested is None:
            pos_raw = point.get("position")
            close_raw = point.get("close")
            if pos_raw is not None and close_raw is not None:
                try:
                    invested = float(pos_raw) * float(close_raw)
                except (TypeError, ValueError):
                    invested = None
        if invested is None or not math.isfinite(invested):
            continue
        ratios.append(max(0.0, min(100.0, invested / equity * 100.0)))
    if not ratios:
        return None, None
    avg = round(sum(ratios) / len(ratios), 2)
    return avg, round(100.0 - avg, 2)


def compute_fee_diagnostics(
    equity_curve: Sequence[Mapping[str, Any]], trades: Sequence[Any] | None = None
) -> tuple[float, float, float | None]:
    """Return ``(total_fees, fee_drag_ratio_pct, fee_drag_ratio_of_gain_pct)``."""
    points = _curve_points(equity_curve)
    initial = points[0][1] if points else 0.0
    final = points[-1][1] if points else 0.0
    total_fees = round(sum(_trade_fee(t) for t in trades or ()), 2)
    drag_pct = round(total_fees / initial * 100.0, 4) if initial > EPS else 0.0
    net_gain = final - initial
    drag_of_gain: float | None = (
        round(total_fees / abs(net_gain) * 100.0, 2) if abs(net_gain) > EPS else None
    )
    return total_fees, drag_pct, drag_of_gain


def build_backtest_analytics(
    equity_curve: Sequence[Mapping[str, Any]],
    *,
    rolling_window: int = 60,
    risk_free_rate: float = 0.02,
    bins: int = 10,
    top_n: int = 3,
    trades: Sequence[Any] | None = None,
) -> BacktestAnalytics:
    """Build all Phase R-2 / S diagnostics from one equity curve (safe on short/empty input)."""
    utilization, idle = compute_position_utilization(equity_curve)
    total_fees, fee_drag_pct, fee_drag_of_gain = compute_fee_diagnostics(equity_curve, trades)
    returns = equity_returns_pct(equity_curve)
    annualized_vol = (
        round(statistics.stdev(returns) * math.sqrt(TRADING_DAYS_PER_YEAR), 4)
        if len(returns) >= 2
        else 0.0
    )
    return BacktestAnalytics(
        return_distribution=compute_return_distribution(equity_curve, bins=bins),
        rolling=compute_rolling_metrics(
            equity_curve, window=rolling_window, risk_free_rate=risk_free_rate
        ),
        top_drawdowns=compute_top_drawdowns(equity_curve, top_n=top_n),
        rolling_window=rolling_window,
        average_position_utilization_pct=utilization,
        idle_cash_ratio_pct=idle,
        total_fees=total_fees,
        fee_drag_ratio_pct=fee_drag_pct,
        fee_drag_ratio_of_gain_pct=fee_drag_of_gain,
        annualized_volatility_pct=annualized_vol,
    )
