"""F16: pure-Python multi-asset drift-and-rebalance backtest (no look-ahead).

On each rebalance date, target weights are solved strictly from returns up to the
previous trading day; day-t returns then drift positions before the trade and friction
cost is charged on the resulting turnover. Research simulation only.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.equity_metrics import compute_equity_metrics, extract_drawdown_periods
from app.domain.portfolio_optimizer import (
    compute_covariance_matrix,
    custom_weights,
    equal_risk_contribution,
    equal_weight,
    inverse_volatility,
    min_variance_pgd,
)

REBALANCE_FREQUENCIES = ("daily", "weekly", "monthly", "quarterly", "buy_and_hold")
ALLOCATION_METHODS = ("equal_weight", "inverse_vol", "min_variance", "erc", "custom_weights")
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
    if allocation_method == "erc":
        return equal_risk_contribution(symbols, cov)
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


# ---- F17: rolling walk-forward out-of-sample validation ----


def run_portfolio_walk_forward(
    dates: Sequence[str],
    close_matrix: Sequence[Sequence[float]],
    symbols: Sequence[str],
    *,
    train_days: int = 90,
    test_days: int = 30,
    allocation_method: str = "inverse_vol",
    max_weight: float = 1.0,
    fee_bps: float = 10.0,
    slippage_bps: float = 5.0,
    initial_capital: float = 100000.0,
    shrinkage: float = 0.1,
) -> dict[str, Any]:
    """Rolling train/test folds; weights solved strictly on train, applied to OOS test."""
    n, total = len(symbols), len(dates)
    if n < 2 or n > 20:
        raise ValueError("标的数必须在 2~20 之间")
    if total < 2 or any(len(row) != total for row in close_matrix):
        raise ValueError("收盘价矩阵与交易日数量不匹配")
    if not 30 <= train_days <= 500 or not 10 <= test_days <= 250:
        raise ValueError("train_days 须在 30~500，test_days 须在 10~250")
    if allocation_method not in ("inverse_vol", "min_variance", "equal_weight"):
        raise ValueError(f"不支持的 Walk-Forward 优化方法: {allocation_method}")
    if max_weight < 1.0 / n - 1e-9 or max_weight > 1.0:
        raise ValueError("max_weight 必须 >= 1/N 且 <= 1")
    if fee_bps < 0 or slippage_bps < 0 or initial_capital <= 0:
        raise ValueError("费率与初始资金参数不合法")

    min_days = train_days + 2 * test_days
    if total < min_days:
        return {
            "has_walk_forward": False,
            "reason": f"共同交易日仅 {total} 天，至少需要 {min_days} 天才能切出 ≥ 2 折（训练 {train_days} / 测试 {test_days}）",
            "folds": [],
            "oos_dates": [],
            "oos_curve": [],
            "oos_benchmark_curve": [],
            "oos_metrics": compute_equity_metrics([], initial_cash=initial_capital),
            "oos_benchmark_metrics": compute_equity_metrics([], initial_cash=initial_capital),
            "stability": {},
            "notice": "样本不足，未执行 Walk-Forward 验证。",
        }

    returns = _daily_returns(close_matrix)
    cost_rate = 2.0 * (fee_bps + slippage_bps) / 10000.0
    asset_values = [initial_capital / n] * n
    bench_values = [initial_capital / n] * n
    oos_dates: list[str] = []
    oos_curve: list[float] = []
    oos_bench_curve: list[float] = []
    folds: list[dict[str, Any]] = []
    prev_weights = [1.0 / n] * n
    fold_index = 0
    start = 0
    while start + train_days + test_days <= total:
        train_end = start + train_days
        test_end = train_end + test_days
        train_returns = [row[max(1, start) : train_end] for row in returns]
        target = solve_target_weights(
            symbols,
            train_returns,
            allocation_method=allocation_method,
            lookback_days=train_days,
            max_weight=max_weight,
            shrinkage=shrinkage,
        )
        w_target = [target[str(s)] for s in symbols]
        total_before = sum(asset_values)
        w_drift = [v / total_before for v in asset_values] if total_before > 0 else [1.0 / n] * n
        switch_turnover = 0.5 * sum(abs(w_target[i] - w_drift[i]) for i in range(n))
        asset_values = [
            total_before * (1.0 - switch_turnover * cost_rate) * w_target[i] for i in range(n)
        ]
        b_total = sum(bench_values)
        b_drift = [v / b_total for v in bench_values] if b_total > 0 else [1.0 / n] * n
        b_turnover = 0.5 * sum(abs(1.0 / n - b_drift[i]) for i in range(n))
        bench_values = [b_total * (1.0 - b_turnover * cost_rate) / n] * n
        fold_start_eq = sum(asset_values)
        fold_bench_start = sum(bench_values)
        fold_curve: list[float] = []
        fold_bench_curve: list[float] = []
        for t in range(train_end, test_end):
            for i in range(n):
                asset_values[i] *= 1.0 + returns[i][t]
                bench_values[i] *= 1.0 + returns[i][t]
            oos_dates.append(dates[t])
            oos_curve.append(sum(asset_values))
            oos_bench_curve.append(sum(bench_values))
            fold_curve.append(sum(asset_values))
            fold_bench_curve.append(sum(bench_values))
        fold_ret = (fold_curve[-1] / fold_start_eq - 1.0) * 100.0 if fold_start_eq > 0 else 0.0
        bench_ret = (
            (fold_bench_curve[-1] / fold_bench_start - 1.0) * 100.0 if fold_bench_start > 0 else 0.0
        )
        fold_metrics = compute_equity_metrics([fold_start_eq, *fold_curve])
        folds.append(
            {
                "fold_index": fold_index,
                "train_range": {"start": dates[start], "end": dates[train_end - 1]},
                "test_range": {"start": dates[train_end], "end": dates[test_end - 1]},
                "weights": {str(symbols[i]): round(w_target[i], 6) for i in range(n)},
                "oos_return": round(fold_ret, 4),
                "benchmark_return": round(bench_ret, 4),
                "excess_return": round(fold_ret - bench_ret, 4),
                "oos_sharpe": fold_metrics["sharpe_ratio"],
                "oos_max_drawdown": fold_metrics["max_drawdown_pct"],
                "weight_turnover_from_prev": round(
                    0.5 * sum(abs(w_target[i] - prev_weights[i]) for i in range(n)), 6
                ),
            }
        )
        prev_weights = w_target
        fold_index += 1
        start += test_days

    wins = sum(1 for f in folds if f["excess_return"] > 0)
    by_asset: dict[str, list[float]] = {str(s): [] for s in symbols}
    for f in folds:
        for s, w in f["weights"].items():
            by_asset.setdefault(s, []).append(w)
    weight_std = {
        s: round(statistics.pstdev(vals), 6) if len(vals) >= 2 else 0.0
        for s, vals in by_asset.items()
    }
    return {
        "has_walk_forward": True,
        "reason": None,
        "folds": folds,
        "oos_dates": oos_dates,
        "oos_curve": [round(v, 4) for v in oos_curve],
        "oos_benchmark_curve": [round(v, 4) for v in oos_bench_curve],
        "oos_metrics": compute_equity_metrics(oos_curve, initial_cash=initial_capital),
        "oos_benchmark_metrics": compute_equity_metrics(
            oos_bench_curve, initial_cash=initial_capital
        ),
        "stability": {
            "win_rate_vs_benchmark": round(wins / len(folds), 4) if folds else 0.0,
            "avg_fold_turnover": round(
                sum(f["weight_turnover_from_prev"] for f in folds) / len(folds), 6
            )
            if folds
            else 0.0,
            "weight_std_by_asset": weight_std,
        },
        "notice": "滚动样本外验证仅基于已入库历史数据，不构成投资建议。",
    }


def compare_portfolio_strategies(
    dates: Sequence[str],
    prices_by_symbol: Mapping[str, Sequence[float]],
    configs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare 2~4 portfolio configurations under identical dates and normalized equity."""
    if len(configs) < 2 or len(configs) > 4:
        raise ValueError("组合对比需要 2~4 套配置")
    symbols = list(prices_by_symbol.keys())
    if len(symbols) < 2 or len(symbols) > 20:
        raise ValueError("标的数必须在 2~20 之间")
    if len(dates) < 20:
        raise ValueError("共同交易日不足 20 天")
    close_matrix = [list(prices_by_symbol[s]) for s in symbols]
    if any(len(row) != len(dates) for row in close_matrix):
        raise ValueError("价格矩阵与交易日长度不匹配")
    strategies: list[dict[str, Any]] = []
    table: list[dict[str, Any]] = []
    for idx, cfg in enumerate(configs):
        name = str(cfg.get("name") or f"策略 {idx + 1}")
        run_cfg = {
            "rebalance_freq": cfg.get("rebalance_freq", "monthly"),
            "allocation_method": cfg.get("allocation_method", "equal_weight"),
            "lookback_days": cfg.get("lookback_days", 60),
            "max_weight": cfg.get("max_weight", 1.0),
        }
        bt = run_portfolio_rebalance_backtest(dates, close_matrix, symbols, **run_cfg)
        curve = [
            round(v / bt["portfolio_curve"][0], 6) if bt["portfolio_curve"][0] > 0 else 1.0
            for v in bt["portfolio_curve"]
        ]
        m = bt["metrics"]
        strategies.append({"name": name, "config": run_cfg, "curve": curve, "metrics": m})
        table.append(
            {
                "name": name,
                "allocation_method": run_cfg["allocation_method"],
                "rebalance_freq": run_cfg["rebalance_freq"],
                "total_return_pct": m["total_return_pct"],
                "sharpe_ratio": m["sharpe_ratio"],
                "max_drawdown_pct": m["max_drawdown_pct"],
                "annualized_vol_pct": m.get("annualized_vol_pct"),
                "total_turnover": bt["total_turnover"],
                "total_cost_pct": bt["total_cost_pct"],
            }
        )
    win_rates: list[dict[str, Any]] = []
    daily = [
        [0.0] + [(c[t] - c[t - 1]) / c[t - 1] for t in range(1, len(c)) if c[t - 1] > 0]
        for c in (s["curve"] for s in strategies)
    ]
    for i in range(len(strategies)):
        for j in range(i + 1, len(strategies)):
            wins = sum(1 for t in range(1, len(dates)) if daily[i][t] > daily[j][t])
            losses = sum(1 for t in range(1, len(dates)) if daily[i][t] < daily[j][t])
            denom = wins + losses
            win_rates.append(
                {
                    "left": strategies[i]["name"],
                    "right": strategies[j]["name"],
                    "win_rate_pct": round(wins / denom * 100.0, 2) if denom else 50.0,
                }
            )
    return {
        "dates": list(dates),
        "symbols": symbols,
        "strategies": strategies,
        "comparison_table": table,
        "pairwise_win_rates": win_rates,
        "notice": "组合擂台为同口径历史模拟对比；不构成收益保证或投资建议。",
    }
