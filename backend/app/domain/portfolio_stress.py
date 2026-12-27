"""F18: pure-Python deterministic portfolio stress scenarios (stdlib only)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.portfolio_optimizer import compute_covariance_matrix

TRADING_DAYS_PER_YEAR = 252
WORST_WINDOW = 20
STRESS_NOTE = "压力情景为确定性研究模拟，不构成投资建议，不写账本、不触发交易。"


def _daily_returns(close_matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for row in close_matrix:
        vals = [float(v) for v in row]
        out.append(
            [0.0]
            + [
                (cur - prev) / prev if prev > 0 else 0.0
                for prev, cur in zip(vals, vals[1:], strict=False)
            ]
        )
    return out


def run_portfolio_stress_test(
    dates: Sequence[str],
    close_matrix: Sequence[Sequence[float]],
    symbols: Sequence[str],
    weights: Mapping[str, float],
    *,
    shrinkage: float = 0.1,
) -> dict[str, Any]:
    """Compute 4 deterministic stress scenarios from current weights and history."""
    n = len(symbols)
    if n < 2 or any(len(row) != len(dates) for row in close_matrix):
        raise ValueError("收盘价矩阵与标的数/交易日不匹配")
    w = [max(0.0, float(weights.get(str(s), 0.0))) for s in symbols]
    total_w = sum(w)
    if total_w <= 0:
        raise ValueError("目标权重总和必须大于 0")
    w = [v / total_w for v in w]
    returns = _daily_returns(close_matrix)
    cov = compute_covariance_matrix(returns, shrinkage=shrinkage)
    sds = [math.sqrt(max(cov[i][i], 1e-12)) for i in range(n)]
    var_daily = math.sqrt(
        max(sum(w[i] * w[j] * cov[i][j] for i in range(n) for j in range(n)), 0.0)
    )
    # Volatility doubled + pairwise correlations shrunk toward 0.9.
    spike_cov = [
        [2.0 * (0.1 * cov[i][i] if i == j else 0.9 * sds[i] * sds[j]) for j in range(n)]
        for i in range(n)
    ]
    spike_var_daily = math.sqrt(
        max(sum(w[i] * w[j] * spike_cov[i][j] for i in range(n) for j in range(n)), 0.0)
    )
    var95 = 1.645 * var_daily * 100.0
    spike_var95 = 1.645 * spike_var_daily * 100.0
    ann_vol = var_daily * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
    spike_ann_vol = spike_var_daily * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0

    # Constant-mix daily portfolio return series for worst historical 20-day window.
    port_returns = [sum(w[i] * returns[i][t] for i in range(n)) for t in range(len(dates))]
    worst_return: float | None = None
    worst_range: dict[str, str | None] = {"start": None, "end": None}
    if len(port_returns) >= WORST_WINDOW:
        for end in range(WORST_WINDOW, len(port_returns) + 1):
            window = port_returns[end - WORST_WINDOW : end]
            cum = 1.0
            for r in window:
                cum *= 1.0 + r
            ret = (cum - 1.0) * 100.0
            if worst_return is None or ret < worst_return:
                worst_return = ret
                worst_range = {"start": dates[end - WORST_WINDOW], "end": dates[end - 1]}

    scenarios = [
        {
            "scenario": "market_crash_10",
            "label": "全市场同步下跌 10%",
            "estimated_return_pct": -10.0,
            "var_95_daily_pct": None,
        },
        {
            "scenario": "market_crash_20",
            "label": "全市场同步下跌 20%",
            "estimated_return_pct": -20.0,
            "var_95_daily_pct": None,
        },
        {
            "scenario": "vol_spike_2x",
            "label": "波动率翻倍 + 相关系数向 0.9 收缩",
            "annualized_vol_pct": round(ann_vol, 4),
            "spike_annualized_vol_pct": round(spike_ann_vol, 4),
            "vol_change_pct": round(spike_ann_vol - ann_vol, 4),
            "var_95_daily_pct": round(var95, 4),
            "spike_var_95_daily_pct": round(spike_var95, 4),
            "estimated_return_pct": None,
        },
        {
            "scenario": "worst_historical_20d",
            "label": "历史最差连续 20 个交易日",
            "estimated_return_pct": round(worst_return, 4) if worst_return is not None else None,
            "period": worst_range,
            "var_95_daily_pct": None,
        },
    ]
    return {
        "scenarios": scenarios,
        "weights": {str(s): round(w[i], 6) for i, s in enumerate(symbols)},
        "note": STRESS_NOTE,
    }
