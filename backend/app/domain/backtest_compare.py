"""Phase S: pure-function cross-run backtest comparison (2~4 saved runs)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.backtest_analytics import build_backtest_analytics

COMPARE_NOTE = (
    "横向对比基于已保存的历史模拟回测记录：按共同交易日对齐并归一化净值，"
    "核心指标矩阵标出各指标最优项。仅用于研究复盘，不构成投资建议或收益保证。"
)
MIN_COMPARE_RUNS = 2
MAX_COMPARE_RUNS = 4


@dataclass(frozen=True)
class CompareRunInput:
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
    trades: Sequence[Any] = ()


def _number(value: Any, default: float | None = None) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number else default  # NaN guard


def _curves_for(
    runs: Sequence[CompareRunInput],
) -> tuple[list[str], dict[int, list[dict[str, Any]]]]:
    maps: dict[int, dict[str, float]] = {}
    all_dates: set[str] = set()
    for run in runs:
        series: dict[str, float] = {}
        for point in run.equity_curve:
            day = point.get("date")
            equity = _number(point.get("equity"))
            if day is None or equity is None:
                continue
            series[str(day)] = equity
        maps[run.run_id] = series
        all_dates.update(series)
    if not maps:
        return [], {}
    common: set[str] | None = None
    for series in maps.values():
        common = set(series) if common is None else common & set(series)
    aligned_dates = sorted(common) if common else sorted(all_dates)
    curves: dict[int, list[dict[str, Any]]] = {}
    for run in runs:
        series = maps[run.run_id]
        sorted_days = sorted(series)
        baseline: float | None = None
        points: list[dict[str, Any]] = []
        for day in aligned_dates:
            equity = series.get(day)
            if equity is None:
                prior = [d for d in sorted_days if d <= day]
                equity = (
                    series[prior[-1]] if prior else (series[sorted_days[0]] if sorted_days else 0.0)
                )
            if baseline is None and equity and equity > 0:
                baseline = equity
            base = baseline if baseline and baseline > 0 else 1.0
            points.append(
                {
                    "date": day,
                    "equity": round(equity, 2),
                    "value": round(equity / base, 4) if equity else 0.0,
                }
            )
        curves[run.run_id] = points
    return aligned_dates, curves


def build_backtest_comparison(runs: Sequence[CompareRunInput]) -> dict[str, Any]:
    """Compare 2~4 runs: aligned normalized curves + metric matrix with best markers."""
    if not (MIN_COMPARE_RUNS <= len(runs) <= MAX_COMPARE_RUNS):
        raise ValueError(f"横向对比需要 {MIN_COMPARE_RUNS}~{MAX_COMPARE_RUNS} 条回测记录")
    ids = [run.run_id for run in runs]
    if len(set(ids)) != len(ids):
        raise ValueError("横向对比的回测记录不可重复")
    aligned_dates, curves = _curves_for(runs)
    enriched: dict[int, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []
    for run in runs:
        risk_free = _number(run.metrics.get("risk_free_rate"), 0.02) or 0.02
        analytics = build_backtest_analytics(
            run.equity_curve, risk_free_rate=risk_free, trades=run.trades
        )
        turnover = 0.0
        for trade in run.trades:
            gross = (
                trade.get("gross") if isinstance(trade, Mapping) else getattr(trade, "gross", 0.0)
            )
            turnover += abs(_number(gross, 0.0) or 0.0)
        turnover_ratio = round(turnover / run.initial_cash, 2) if run.initial_cash > 0 else 0.0
        derived = {
            "annualized_return_pct": _number(run.metrics.get("annualized_return_pct")),
            "sharpe_ratio": _number(run.metrics.get("sharpe_ratio")),
            "calmar_ratio": _number(run.metrics.get("calmar_ratio")),
            "max_drawdown_pct": _number(run.metrics.get("max_drawdown_pct")),
            "win_rate_pct": _number(run.metrics.get("win_rate_pct")),
            "turnover_ratio": turnover_ratio,
            "fee_drag_ratio_pct": analytics.fee_drag_ratio_pct,
            "annualized_volatility_pct": analytics.annualized_volatility_pct,
            "average_position_utilization_pct": analytics.average_position_utilization_pct,
            "idle_cash_ratio_pct": analytics.idle_cash_ratio_pct,
            "total_fees": analytics.total_fees,
        }
        enriched[run.run_id] = derived
        items.append(
            {
                "id": run.run_id,
                "code": run.code,
                "name": run.name,
                "label": f"#{run.run_id} {run.code} {run.name} · {run.strategy_name}",
                "strategy_name": run.strategy_name,
                "params": dict(run.params),
                "start_date": run.start_date,
                "end_date": run.end_date,
                "initial_cash": run.initial_cash,
                "metrics": dict(run.metrics) | derived,
                "normalized_curve": curves.get(run.run_id, []),
            }
        )
    metric_specs = [
        ("annualized_return_pct", "年化收益率", "%", "higher"),
        ("sharpe_ratio", "夏普比率", "", "higher"),
        ("calmar_ratio", "卡玛比率", "", "higher"),
        ("max_drawdown_pct", "最大回撤", "%", "lower"),
        ("win_rate_pct", "胜率", "%", "higher"),
        ("turnover_ratio", "换手率", "x", "none"),
        ("fee_drag_ratio_pct", "费用拖累比", "%", "lower"),
        ("annualized_volatility_pct", "年化波动率", "%", "lower"),
        ("average_position_utilization_pct", "平均仓位利用率", "%", "none"),
    ]
    metric_matrix: list[dict[str, Any]] = []
    best_by_metric: dict[str, int | None] = {}
    for key, label, unit, better in metric_specs:
        values = {str(run.run_id): enriched[run.run_id].get(key) for run in runs}
        present = [(run.run_id, values[str(run.run_id)]) for run in runs]
        present = [(rid, val) for rid, val in present if val is not None]
        best_id: int | None = None
        if present and better in {"higher", "lower"}:
            if better == "higher":
                best_id = max(present, key=lambda pair: (pair[1], -pair[0]))[0]
            else:
                best_id = min(present, key=lambda pair: (pair[1], pair[0]))[0]
        best_by_metric[key] = best_id
        metric_matrix.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "better": better,
                "values": values,
                "best_run_id": best_id,
            }
        )
    return {
        "run_ids": ids,
        "aligned_dates": aligned_dates,
        "date_range": {
            "start": aligned_dates[0] if aligned_dates else None,
            "end": aligned_dates[-1] if aligned_dates else None,
            "points": len(aligned_dates),
        },
        "items": items,
        "curves": [
            {
                "run_id": run.run_id,
                "code": run.code,
                "name": run.name,
                "strategy_name": run.strategy_name,
                "points": curves.get(run.run_id, []),
            }
            for run in runs
        ],
        "metric_matrix": metric_matrix,
        "best_by_metric": best_by_metric,
        "notice": COMPARE_NOTE,
    }
