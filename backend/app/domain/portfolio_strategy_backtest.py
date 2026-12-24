"""Phase U Stage 4: pure-function strategy combination and parameter heatmap."""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.backtest import (
    DEFAULT_RISK_FREE_RATE,
    STRATEGY_SCHEMAS,
    BacktestBar,
    compute_calmar_ratio,
    compute_sharpe_ratio,
    run_backtest,
    validate_backtest_params,
)

MIN_COMBINE_RUNS = 2
MAX_COMBINE_RUNS = 5
MIN_HEATMAP_AXIS = 2
MAX_HEATMAP_AXIS = 6
MAX_HEATMAP_CELLS = 36
TRADING_DAYS_PER_YEAR = 252
EPS = 1e-9

COMBINE_NOTE = (
    "组合合成基于已保存的历史模拟回测记录：按共同交易日对齐并将各子策略净值归一化后"
    "按权重合成，展示组合年化/夏普/卡玛/最大回撤/波动率与日收益相关系数矩阵。"
    "仅用于研究复盘，不构成投资建议或收益保证。"
)
HEATMAP_NOTE = (
    "双参数敏感性热力图基于历史模拟行情逐格确定性回测；连续高分区（参数高原）通常比"
    "孤立尖峰更稳健。仅用于研究辅助，不构成投资建议或收益保证。"
)

HEATMAP_METRICS: dict[str, dict[str, Any]] = {
    "sharpe": {"key": "sharpe_ratio", "label": "夏普比率", "higher_is_better": True},
    "annualized": {
        "key": "annualized_return_pct",
        "label": "年化收益率",
        "higher_is_better": True,
    },
    "max_drawdown": {
        "key": "max_drawdown_pct",
        "label": "最大回撤",
        "higher_is_better": False,
    },
}


@dataclass(frozen=True)
class CombineRunInput:
    run_id: int
    code: str
    name: str
    strategy_name: str
    params: Mapping[str, Any]
    start_date: str
    end_date: str
    initial_cash: float
    metrics: Mapping[str, Any]
    equity_curve: Sequence[Mapping[str, Any]]
    weight: float


@dataclass
class CombineResult:
    run_ids: list[int]
    weights: dict[str, float]
    aligned_dates: list[str]
    date_range: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    metrics: dict[str, Any]
    components: list[dict[str, Any]] = field(default_factory=list)
    correlation: dict[str, Any] = field(default_factory=dict)
    notice: str = COMBINE_NOTE


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _curve_by_date(curve: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for point in curve:
        raw_date = point.get("date")
        equity = _number(point.get("equity"))
        if raw_date is None or equity is None:
            continue
        out[str(raw_date)] = equity
    return out


def _daily_returns(values: Sequence[float]) -> list[float]:
    out: list[float] = []
    for prev, cur in zip(values, values[1:], strict=False):
        if prev > EPS:
            out.append((cur - prev) / prev)
    return out


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 2:
        return None
    x = xs[:n]
    y = ys[:n]
    mx = sum(x) / n
    my = sum(y) / n
    vx = sum((v - mx) ** 2 for v in x)
    vy = sum((v - my) ** 2 for v in y)
    if vx <= EPS or vy <= EPS:
        return None
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    value = cov / math.sqrt(vx * vy)
    return round(max(-1.0, min(1.0, value)), 4)


def _max_drawdown(curve: Sequence[Mapping[str, Any]]) -> float:
    peak = 0.0
    max_dd = 0.0
    for point in curve:
        equity = _number(point.get("equity"))
        if equity is None:
            continue
        peak = max(peak, equity)
        if peak > EPS:
            max_dd = max(max_dd, (peak - equity) / peak * 100.0)
    return max_dd


def combine_strategy_runs(
    runs: Sequence[CombineRunInput], *, risk_free_rate: float = DEFAULT_RISK_FREE_RATE
) -> CombineResult:
    """Combine 2~5 saved runs into a weighted composite equity curve (common dates)."""
    if not (MIN_COMBINE_RUNS <= len(runs) <= MAX_COMBINE_RUNS):
        raise ValueError(f"组合合成需要 {MIN_COMBINE_RUNS}~{MAX_COMBINE_RUNS} 条回测记录")
    if risk_free_rate < 0 or risk_free_rate > 1:
        raise ValueError("risk_free_rate 必须在 [0, 1] 之间")
    ids = [run.run_id for run in runs]
    if len(set(ids)) != len(ids):
        raise ValueError("组合合成的回测记录不可重复")
    weights: list[float] = []
    for run in runs:
        weight = _number(run.weight)
        if weight is None or weight <= 0:
            raise ValueError(f"回测 #{run.run_id} 的权重必须为正数")
        weights.append(weight)
    total_weight = sum(weights)
    normalized = [w / total_weight for w in weights]

    series = [_curve_by_date(run.equity_curve) for run in runs]
    common: set[str] | None = None
    for item in series:
        common = set(item) if common is None else common & set(item)
    common_dates = sorted(common or set())
    if len(common_dates) < 2:
        raise ValueError("所选回测记录共同交易日不足 2 天，无法合成组合净值")

    normalized_series: list[list[float]] = []
    for item in series:
        base = item[common_dates[0]]
        if base <= EPS:
            raise ValueError("回测净值基准必须大于 0")
        normalized_series.append([item[d] / base for d in common_dates])
    return _build_combine_result(
        runs, normalized, normalized_series, common_dates, risk_free_rate=risk_free_rate
    )


def _build_combine_result(
    runs: Sequence[CombineRunInput],
    normalized: Sequence[float],
    normalized_series: Sequence[Sequence[float]],
    common_dates: Sequence[str],
    *,
    risk_free_rate: float,
) -> CombineResult:
    ids = [run.run_id for run in runs]
    initial_cash = 100000.0
    composite_values: list[float] = []
    composite_curve: list[dict[str, Any]] = []
    for idx, day in enumerate(common_dates):
        value = sum(
            w * value_series[idx]
            for w, value_series in zip(normalized, normalized_series, strict=True)
        )
        equity = initial_cash * value
        composite_values.append(equity)
        composite_curve.append({"date": day, "equity": round(equity, 2), "value": round(value, 4)})
    total_return_pct = (composite_values[-1] / initial_cash - 1.0) * 100.0
    annualized = (
        ((composite_values[-1] / initial_cash) ** (TRADING_DAYS_PER_YEAR / len(common_dates)) - 1.0)
        * 100.0
        if composite_values[-1] > 0
        else 0.0
    )
    max_dd = _max_drawdown(composite_curve)
    sharpe = compute_sharpe_ratio(composite_values, risk_free_rate=risk_free_rate)
    calmar = compute_calmar_ratio(annualized, max_dd)
    daily_returns = _daily_returns(composite_values)
    volatility = (
        statistics.stdev(daily_returns) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
        if len(daily_returns) >= 2
        else 0.0
    )
    component_returns = [_daily_returns(list(vals)) for vals in normalized_series]
    matrix: list[list[float | None]] = []
    for i, ri in enumerate(component_returns):
        row: list[float | None] = []
        for j, rj in enumerate(component_returns):
            row.append(1.0 if i == j else _pearson(ri, rj))
        matrix.append(row)
    labels = [f"#{run.run_id} {run.code} {run.name} · {run.strategy_name}" for run in runs]
    components: list[dict[str, Any]] = []
    for run, weight, norm_values, rets in zip(
        runs, normalized, normalized_series, component_returns, strict=True
    ):
        comp_total = (norm_values[-1] - 1.0) * 100.0
        comp_annual = (
            ((norm_values[-1]) ** (TRADING_DAYS_PER_YEAR / len(norm_values)) - 1.0) * 100.0
            if norm_values[-1] > 0
            else 0.0
        )
        comp_vol = (
            statistics.stdev(rets) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
            if len(rets) >= 2
            else 0.0
        )
        components.append(
            {
                "run_id": run.run_id,
                "code": run.code,
                "name": run.name,
                "strategy_name": run.strategy_name,
                "params": dict(run.params),
                "start_date": run.start_date,
                "end_date": run.end_date,
                "weight": round(weight, 6),
                "weight_pct": round(weight * 100.0, 2),
                "normalized_total_return_pct": round(comp_total, 2),
                "normalized_annualized_return_pct": round(comp_annual, 2),
                "annualized_volatility_pct": round(comp_vol, 2),
                "sample_size": len(rets),
            }
        )
    return CombineResult(
        run_ids=ids,
        weights={str(run_id): round(w, 6) for run_id, w in zip(ids, normalized, strict=True)},
        aligned_dates=list(common_dates),
        date_range={"start": common_dates[0], "end": common_dates[-1], "points": len(common_dates)},
        equity_curve=composite_curve,
        metrics={
            "total_return_pct": round(total_return_pct, 2),
            "annualized_return_pct": round(annualized, 2),
            "sharpe_ratio": sharpe,
            "calmar_ratio": calmar,
            "max_drawdown_pct": round(max_dd, 2),
            "annualized_volatility_pct": round(volatility, 2),
            "final_equity": round(composite_values[-1], 2),
            "initial_cash": initial_cash,
            "bar_count": len(common_dates),
            "risk_free_rate": risk_free_rate,
        },
        components=components,
        correlation={
            "run_ids": ids,
            "labels": labels,
            "matrix": matrix,
            "sample_size": max(0, len(common_dates) - 1),
        },
        notice=COMBINE_NOTE,
    )


def build_parameter_heatmap(
    bars: Sequence[BacktestBar],
    *,
    strategy: str,
    x_param: str,
    x_values: Sequence[Any],
    y_param: str,
    y_values: Sequence[Any],
    fixed_params: Mapping[str, Any] | None = None,
    metric: str = "sharpe",
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    start=None,
    end=None,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Run a 2-parameter grid (2~6 each, <=36 cells) and summarize plateau quality."""
    if strategy not in STRATEGY_SCHEMAS:
        raise ValueError(f"不支持的策略: {strategy}")
    if metric not in HEATMAP_METRICS:
        raise ValueError(f"不支持的指标: {metric}")
    schema = STRATEGY_SCHEMAS[strategy]["parameters"]
    if x_param not in schema or y_param not in schema:
        raise ValueError("热力图参数必须是该策略的合法参数")
    if x_param == y_param:
        raise ValueError("x/y 参数维度不能相同")
    xs = list(dict.fromkeys(x_values))
    ys = list(dict.fromkeys(y_values))
    if not (MIN_HEATMAP_AXIS <= len(xs) <= MAX_HEATMAP_AXIS):
        raise ValueError(f"{x_param} 候选数必须在 {MIN_HEATMAP_AXIS}~{MAX_HEATMAP_AXIS} 之间")
    if not (MIN_HEATMAP_AXIS <= len(ys) <= MAX_HEATMAP_AXIS):
        raise ValueError(f"{y_param} 候选数必须在 {MIN_HEATMAP_AXIS}~{MAX_HEATMAP_AXIS} 之间")
    if len(xs) * len(ys) > MAX_HEATMAP_CELLS:
        raise ValueError(f"网格点数超过上限 {MAX_HEATMAP_CELLS}")
    fixed = dict(fixed_params or {})
    unknown_fixed = set(fixed) - set(schema)
    if unknown_fixed:
        raise ValueError(f"不支持的固定参数: {', '.join(sorted(unknown_fixed))}")
    cells: list[dict[str, Any]] = []
    evaluated = 0
    skipped = 0
    empty_metrics = {
        "total_return_pct": None,
        "annualized_return_pct": None,
        "sharpe_ratio": None,
        "calmar_ratio": None,
        "max_drawdown_pct": None,
        "trade_count": None,
    }
    for yi, y_val in enumerate(ys):
        for xi, x_val in enumerate(xs):
            raw_params = {**fixed, x_param: x_val, y_param: y_val}
            try:
                params = validate_backtest_params(strategy, raw_params)
                result = run_backtest(
                    list(bars),
                    strategy=strategy,
                    params=params,
                    initial_cash=initial_cash,
                    fee_rate=fee_rate,
                    slippage_bps=slippage_bps,
                    risk_free_rate=risk_free_rate,
                    start=start,
                    end=end,
                    data_source=data_source,
                    market_rules=market_rules,
                    fee_model=fee_model,
                    code=code,
                    exchange=exchange,
                    security_type=security_type,
                    name=name,
                )
            except ValueError as exc:
                skipped += 1
                cell = {
                    "x_index": xi,
                    "y_index": yi,
                    "x": x_val,
                    "y": y_val,
                    "params": raw_params,
                    "valid": False,
                    "error": str(exc),
                    **empty_metrics,
                }
            else:
                evaluated += 1
                m = result.metrics
                cell = {
                    "x_index": xi,
                    "y_index": yi,
                    "x": x_val,
                    "y": y_val,
                    "params": params,
                    "valid": True,
                    "error": None,
                    "total_return_pct": m.total_return_pct,
                    "annualized_return_pct": m.annualized_return_pct,
                    "sharpe_ratio": m.sharpe_ratio,
                    "calmar_ratio": m.calmar_ratio,
                    "max_drawdown_pct": m.max_drawdown_pct,
                    "trade_count": m.trade_count,
                }
            cells.append(cell)
    if evaluated == 0:
        raise ValueError("网格内没有有效参数组合")
    return _heatmap_summary(
        cells=cells,
        xs=xs,
        ys=ys,
        strategy=strategy,
        x_param=x_param,
        y_param=y_param,
        metric=metric,
        evaluated=evaluated,
        skipped=skipped,
        risk_free_rate=risk_free_rate,
    )


def _heatmap_summary(
    *,
    cells: list[dict[str, Any]],
    xs: list[Any],
    ys: list[Any],
    strategy: str,
    x_param: str,
    y_param: str,
    metric: str,
    evaluated: int,
    skipped: int,
    risk_free_rate: float,
) -> dict[str, Any]:
    spec = HEATMAP_METRICS[metric]
    metric_key = str(spec["key"])
    higher = bool(spec["higher_is_better"])
    valid_cells = [c for c in cells if c["valid"] and c[metric_key] is not None]
    if higher:
        best = max(valid_cells, key=lambda c: float(c[metric_key]))
    else:
        best = min(valid_cells, key=lambda c: float(c[metric_key]))
    best_value = float(best[metric_key])
    neighbors: list[float] = []
    by_xy = {(int(c["x_index"]), int(c["y_index"])): c for c in valid_cells}
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cand = by_xy.get((int(best["x_index"]) + dx, int(best["y_index"]) + dy))
        if cand is not None:
            neighbors.append(float(cand[metric_key]))
    neighbor_avg = round(sum(neighbors) / len(neighbors), 4) if neighbors else None
    threshold = best_value * 0.6 if higher else best_value * 1.25
    is_plateau = bool(neighbors) and (
        (neighbor_avg is not None and higher and neighbor_avg >= threshold)
        or (neighbor_avg is not None and not higher and neighbor_avg <= threshold)
    )
    return {
        "strategy": strategy,
        "x_param": x_param,
        "y_param": y_param,
        "x_values": xs,
        "y_values": ys,
        "metric": metric,
        "metric_key": metric_key,
        "metric_label": str(spec["label"]),
        "higher_is_better": higher,
        "cells": cells,
        "evaluated_count": evaluated,
        "skipped_invalid": skipped,
        "max_cells": MAX_HEATMAP_CELLS,
        "best_cell": {
            "x": best["x"],
            "y": best["y"],
            "value": best_value,
            "params": best["params"],
        },
        "plateau_analysis": {
            "is_plateau": is_plateau,
            "neighbor_count": len(neighbors),
            "neighbor_average": neighbor_avg,
            "best_value": best_value,
            "quality": "plateau" if is_plateau else "isolated_peak",
            "note": "邻域均值接近最优值，呈现稳定参数高原。"
            if is_plateau
            else "最优格与邻域差异较大，需警惕孤立过拟合尖峰。",
        },
        "risk_free_rate": risk_free_rate,
        "notice": HEATMAP_NOTE,
    }
