"""A17: pure-Python 2D parameter sensitivity / plateau scanner (zero DB/IO).

Deterministically evaluates a 2D grid over F16::run_portfolio_rebalance_backtest and scores
each cell by neighborhood mean minus dispersion to prefer high-plateau centers over isolated
sharpe spikes. Research aid only; no trading, no ledger writes.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from app.domain.portfolio_backtest import (
    ALLOCATION_METHODS,
    REBALANCE_FREQUENCIES,
    run_portfolio_rebalance_backtest,
)

SUPPORTED_PARAMS = ("lookback_days", "rebalance_freq", "max_weight", "allocation_method")
MAX_GRID_CELLS = 36
MIN_COMMON_DAYS = 20
SCAN_NOTICE = (
    "参数高原扫描为确定性历史模拟；稳健分 = 邻域均值 - 邻域离散度，"
    "用于抑制孤立尖峰过拟合，不构成收益保证或买卖指令。"
)


def _validate_param(name: str, values: Sequence[Any], n: int) -> None:
    if name not in SUPPORTED_PARAMS:
        raise ValueError(f"不支持的扫描参数: {name}")
    if not values:
        raise ValueError(f"{name} 不能为空")
    for v in values:
        if name == "lookback_days":
            if int(v) < 2:
                raise ValueError("lookback_days 必须 >= 2")
        elif name == "rebalance_freq" and v not in REBALANCE_FREQUENCIES:
            raise ValueError(f"不支持的再平衡频率: {v}")
        elif name == "max_weight" and (float(v) < 1.0 / n - 1e-9 or float(v) > 1.0):
            raise ValueError("max_weight 必须 >= 1/N 且 <= 1")
        elif name == "allocation_method" and v not in ALLOCATION_METHODS:
            raise ValueError(f"不支持的权重优化方法: {v}")


def robustness_score(grid: Sequence[Sequence[float]], i: int, j: int) -> float:
    """Neighborhood (8-connected) mean minus dispersion; penalizes isolated spikes."""
    rows, cols = len(grid), len(grid[0])
    vals = [grid[i][j]]
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di == 0 and dj == 0:
                continue
            ni, nj = i + di, j + dj
            if 0 <= ni < rows and 0 <= nj < cols:
                vals.append(grid[ni][nj])
    return round(statistics.mean(vals) - statistics.pstdev(vals), 6)


def scan_parameter_grid(
    dates: Sequence[str],
    prices_by_symbol: Mapping[str, Sequence[float]],
    x_param: str,
    x_values: Sequence[Any],
    y_param: str,
    y_values: Sequence[Any],
    base_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a 2D grid and return metric matrices, best cell and most robust plateau."""
    cfg = dict(base_config or {})
    symbols = [str(s) for s in cfg.get("symbols", list(prices_by_symbol.keys()))]
    n = len(symbols)
    if n < 2 or n > 20:
        raise ValueError("标的数必须在 2~20 之间")
    if len(dates) < MIN_COMMON_DAYS:
        raise ValueError(f"共同交易日不足 {MIN_COMMON_DAYS} 天")
    close_matrix = [list(prices_by_symbol[s]) for s in symbols]
    if any(len(row) != len(dates) for row in close_matrix):
        raise ValueError("价格矩阵与交易日长度不匹配")
    if x_param == y_param:
        raise ValueError("x_param 与 y_param 不能相同")
    if len(x_values) * len(y_values) > MAX_GRID_CELLS:
        raise ValueError(f"网格总点数不能超过 {MAX_GRID_CELLS}")
    _validate_param(x_param, x_values, n)
    _validate_param(y_param, y_values, n)

    cols = len(x_values)
    rows = len(y_values)
    sharpe_matrix: list[list[float]] = [[0.0] * cols for _ in range(rows)]
    return_matrix: list[list[float]] = [[0.0] * cols for _ in range(rows)]
    drawdown_matrix: list[list[float]] = [[0.0] * cols for _ in range(rows)]
    cells: list[dict[str, Any]] = []
    for j, xv in enumerate(x_values):
        for i, yv in enumerate(y_values):
            run_cfg = {
                "rebalance_freq": cfg.get("rebalance_freq", "monthly"),
                "allocation_method": cfg.get("allocation_method", "equal_weight"),
                "lookback_days": cfg.get("lookback_days", 60),
                "max_weight": cfg.get("max_weight", 1.0),
                "initial_capital": cfg.get("initial_capital", 100000.0),
                "fee_bps": cfg.get("fee_bps", 10.0),
                "slippage_bps": cfg.get("slippage_bps", 5.0),
                "shrinkage": cfg.get("shrinkage", 0.1),
                x_param: xv,
                y_param: yv,
            }
            result = run_portfolio_rebalance_backtest(dates, close_matrix, symbols, **run_cfg)
            m = result["metrics"]
            sharpe_matrix[i][j] = float(m["sharpe_ratio"])
            return_matrix[i][j] = float(m["total_return_pct"])
            drawdown_matrix[i][j] = float(m["max_drawdown_pct"])
            cells.append(
                {
                    "x_value": xv,
                    "y_value": yv,
                    "sharpe": sharpe_matrix[i][j],
                    "total_return": return_matrix[i][j],
                    "max_drawdown": drawdown_matrix[i][j],
                }
            )
    for cell in cells:
        i = y_values.index(cell["y_value"])
        j = x_values.index(cell["x_value"])
        cell["robustness_score"] = robustness_score(sharpe_matrix, i, j)
    best_idx = max(range(len(cells)), key=lambda k: cells[k]["sharpe"])
    robust_idx = max(range(len(cells)), key=lambda k: cells[k]["robustness_score"])
    return {
        "x_param": x_param,
        "y_param": y_param,
        "x_values": list(x_values),
        "y_values": list(y_values),
        "symbols": symbols,
        "sharpe_matrix": sharpe_matrix,
        "return_matrix": return_matrix,
        "drawdown_matrix": drawdown_matrix,
        "cells": cells,
        "best_cell": cells[best_idx],
        "most_robust_cell": cells[robust_idx],
        "notice": SCAN_NOTICE,
    }
