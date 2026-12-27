"""F16: pure-Python multi-asset drift-and-rebalance backtest (no look-ahead).

On each rebalance date, target weights are solved strictly from returns up to the
previous trading day; day-t returns then drift positions before the trade and friction
cost is charged on the resulting turnover. Research simulation only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.equity_metrics import compute_equity_metrics, extract_drawdown_periods
from app.domain.portfolio_optimizer import (
    compute_covariance_matrix,
    custom_weights,
    equal_weight,
    inverse_volatility,
    min_variance_pgd,
)

REBALANCE_FREQUENCIES = ("daily", "weekly", "monthly", "quarterly", "buy_and_hold")
ALLOCATION_METHODS = ("equal_weight", "inverse_vol", "min_variance", "custom_weights")
MAX_REBALANCE_EVENTS = 60


def _period_key(day: str, freq: str) -> tuple[int, ...]:
    from datetime import date

    d = date.fromisoformat(day)
    if freq == "daily":
        return (d.year, d.month, d.day)
    if freq == "weekly":
        iso = d.isocalendar()
        return (iso.year, iso.week)
    if freq == "monthly":
        return (d.year, d.month)
    if freq == "quarterly":
        return (d.year, (d.month - 1) // 3)
    return (d.year,)


def _daily_returns(close_matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for row in close_matrix:
        vals = [float(v) for v in row]
        returns = [0.0]
        for prev, cur in zip(vals, vals[1:], strict=False):
            returns.append((cur - prev) / prev if prev > 0 else 0.0)
        out.append(returns)
    return out


def solve_target_weights(
    symbols: Sequence[str],
    returns_matrix: Sequence[Sequence[float]],
    *,
    allocation_method: str,
    lookback_days: int = 60,
    max_weight: float = 1.0,
    custom: Mapping[str, float] | None = None,
    shrinkage: float = 0.1,
) -> dict[str, float]:
    """Solve weights from a strictly historical returns window."""
    if allocation_method == "equal_weight":
        return equal_weight(symbols)
    if allocation_method == "custom_weights":
        return custom_weights(symbols, custom or {})
    window = [list(row[-lookback_days:]) for row in returns_matrix]
    cov = compute_covariance_matrix(window, shrinkage=shrinkage)
    if allocation_method == "inverse_vol":
        return inverse_volatility(symbols, cov)
    if allocation_method == "min_variance":
        return min_variance_pgd(symbols, cov, max_weight=max_weight)
    raise ValueError(f"不支持的权重优化方法: {allocation_method}")


def run_portfolio_rebalance_backtest(
    dates: Sequence[str],
    close_matrix: Sequence[Sequence[float]],
    symbols: Sequence[str],
    *,
    rebalance_freq: str = "monthly",
    allocation_method: str = "equal_weight",
    lookback_days: int = 60,
    max_weight: float = 1.0,
    initial_capital: float = 100000.0,
    fee_bps: float = 10.0,
    slippage_bps: float = 5.0,
    custom_weights_map: Mapping[str, float] | None = None,
    shrinkage: float = 0.1,
) -> dict[str, Any]:
    """Simulate drift + periodic rebalance over aligned close prices."""
    n, t_count = len(symbols), len(dates)
    if n < 2 or n > 20:
        raise ValueError("标的数必须在 2~20 之间")
    if t_count < 2 or any(len(row) != t_count for row in close_matrix):
        raise ValueError("收盘价矩阵与交易日数量不匹配")
    if rebalance_freq not in REBALANCE_FREQUENCIES:
        raise ValueError(f"不支持的再平衡频率: {rebalance_freq}")
    if allocation_method not in ALLOCATION_METHODS:
        raise ValueError(f"不支持的权重优化方法: {allocation_method}")
    if max_weight < 1.0 / n - 1e-9 or max_weight > 1.0:
        raise ValueError("max_weight 必须 >= 1/N 且 <= 1")
    if lookback_days < 2 or fee_bps < 0 or slippage_bps < 0 or initial_capital <= 0:
        raise ValueError("lookback_days / 费率 / 初始资金参数不合法")

    returns = _daily_returns(close_matrix)
    asset_values = [initial_capital / n] * n
    bench_values = [initial_capital / n] * n
    curve: list[float] = []
    bench_curve: list[float] = []
    events: list[dict[str, Any]] = []
    total_turnover = 0.0
    total_cost_pct = 0.0
    cost_rate = 2.0 * (fee_bps + slippage_bps) / 10000.0
    prev_key = _period_key(dates[0], rebalance_freq) if rebalance_freq != "buy_and_hold" else None

    for t in range(t_count):
        for i in range(n):
            asset_values[i] *= 1.0 + returns[i][t]
            bench_values[i] *= 1.0 + returns[i][t]
        key = _period_key(dates[t], rebalance_freq) if rebalance_freq != "buy_and_hold" else None
        is_rebalance = (
            t == 0
            or (rebalance_freq == "daily" and True)
            or (rebalance_freq != "buy_and_hold" and key != prev_key)
        )
        prev_key = key
        if is_rebalance:
            hist = [row[max(1, t - lookback_days) : t] for row in returns]
            target = solve_target_weights(
                symbols,
                hist,
                allocation_method=allocation_method,
                lookback_days=lookback_days,
                max_weight=max_weight,
                custom=custom_weights_map,
                shrinkage=shrinkage,
            )
            w_target = [target[str(s)] for s in symbols]
            drift_total = sum(asset_values)
            w_drift = [v / drift_total for v in asset_values] if drift_total > 0 else [1.0 / n] * n
            turnover = 0.5 * sum(abs(w_target[i] - w_drift[i]) for i in range(n))
            cost_pct = turnover * cost_rate
            total_turnover += turnover
            total_cost_pct += cost_pct
            post = drift_total * (1.0 - cost_pct)
            asset_values = [post * w_target[i] for i in range(n)]
            # Equal-weight benchmark under the identical friction model.
            b_total = sum(bench_values)
            b_drift = [v / b_total for v in bench_values] if b_total > 0 else [1.0 / n] * n
            b_turnover = 0.5 * sum(abs(1.0 / n - b_drift[i]) for i in range(n))
            b_cost = b_turnover * cost_rate
            b_post = b_total * (1.0 - b_cost)
            bench_values = [b_post / n] * n
            events.append(
                {
                    "date": dates[t],
                    "pre_weights": {str(symbols[i]): round(w_drift[i], 6) for i in range(n)},
                    "target_weights": {str(symbols[i]): round(w_target[i], 6) for i in range(n)},
                    "turnover": round(turnover, 6),
                    "cost_pct": round(cost_pct * 100.0, 6),
                }
            )
        curve.append(sum(asset_values))
        bench_curve.append(sum(bench_values))

    metrics = compute_equity_metrics(curve, initial_cash=initial_capital)
    bench_metrics = compute_equity_metrics(bench_curve, initial_cash=initial_capital)
    return {
        "dates": list(dates),
        "symbols": [str(s) for s in symbols],
        "portfolio_curve": [round(v, 4) for v in curve],
        "benchmark_equal_weight_curve": [round(v, 4) for v in bench_curve],
        "asset_curves": [
            [
                round(float(row[t]) / float(row[0]), 6) if float(row[0]) > 0 else 1.0
                for t in range(t_count)
            ]
            for row in close_matrix
        ],
        "metrics": metrics,
        "benchmark_metrics": bench_metrics,
        "excess_return": round(metrics["total_return_pct"] - bench_metrics["total_return_pct"], 4),
        "drawdowns": extract_drawdown_periods(dates, curve, top_n=3),
        "total_turnover": round(total_turnover, 6),
        "avg_rebalance_turnover": round(total_turnover / len(events), 6) if events else 0.0,
        "total_cost_pct": round(total_cost_pct * 100.0, 6),
        "rebalance_count": len(events),
        "rebalance_events": events[-MAX_REBALANCE_EVENTS:],
    }
