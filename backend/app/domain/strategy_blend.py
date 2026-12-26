"""F10: pure-function multi-strategy weighted blend on a single symbol.

Runs each configured strategy with default parameters through the existing deterministic
backtest engine (stateless or strict stateful_event), then aligns their daily equity
curves by date and computes a weighted blended equity curve and summary metrics.
No external heavy dependencies; never writes `ledger_transactions`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.backtest import (
    DEFAULT_RISK_FREE_RATE,
    STRATEGY_SCHEMAS,
    TRADING_DAYS_PER_YEAR,
    BacktestBar,
    StrategyName,
    compute_sharpe_ratio,
    run_backtest,
)
from app.domain.backtest_stateful import (
    EXECUTION_MODEL_STATEFUL,
    EXECUTION_MODEL_STATELESS,
    run_stateful_backtest,
)
from app.domain.latest_signals import MIN_REQUIRED_BARS
from app.domain.strategy_compare import _default_params

BLEND_NOTICE = (
    "多策略权重叠加：各策略默认参数、相同标的/区间/费用与 A 股规则下分别回测，"
    "按共同交易日对齐后加权合成净值曲线；仅历史模拟研究辅助，不构成投资建议，不写账本。"
)


def normalize_blend_weights(
    weights: Mapping[str, float], *, allowed: Sequence[str] | None = None
) -> dict[str, float]:
    """Validate non-negative finite weights and normalize them to sum to 1."""
    if not weights:
        raise ValueError("weights 不能为空")
    allowed_set = set(allowed or [name.value for name in StrategyName])
    for key, value in weights.items():
        if key not in allowed_set:
            raise ValueError(f"不支持的策略: {key}")
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"策略 {key} 权重必须是有限数字")
        if value < 0:
            raise ValueError(f"策略 {key} 权重不能为负")
    total = float(sum(float(v) for v in weights.values()))
    if total <= 0:
        raise ValueError("权重总和必须大于 0")
    return {key: float(value) / total for key, value in weights.items()}


@dataclass(frozen=True)
class BlendCurveResult:
    normalized_weights: dict[str, float]
    blended_metrics: dict[str, Any]
    dates: list[str]
    blended_curve: list[float]
    strategy_curves: dict[str, list[float]]


@dataclass(frozen=True)
class BlendBacktestResult:
    normalized_weights: dict[str, float]
    blended_metrics: dict[str, Any]
    dates: list[str]
    blended_curve: list[float]
    strategy_curves: dict[str, list[float]]
    degraded_strategies: list[str] = field(default_factory=list)
    execution_model: str = EXECUTION_MODEL_STATELESS
    notice: str = BLEND_NOTICE


def _metrics_from_curve(
    curve: Sequence[float], *, initial_cash: float, risk_free_rate: float
) -> dict[str, Any]:
    if not curve:
        return {
            "total_return_pct": 0.0,
            "annualized_return_pct": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown_pct": 0.0,
            "final_equity": float(initial_cash),
            "bar_count": 0,
        }
    peak = 0.0
    max_dd = 0.0
    for eq in curve:
        peak = max(peak, eq)
        if peak > 0:
            max_dd = max(max_dd, (peak - eq) / peak * 100.0)
    final = float(curve[-1])
    total_return = (final - initial_cash) / initial_cash * 100.0 if initial_cash > 0 else 0.0
    annualized = (
        ((final / initial_cash) ** (TRADING_DAYS_PER_YEAR / len(curve)) - 1) * 100.0
        if initial_cash > 0 and final > 0
        else 0.0
    )
    return {
        "total_return_pct": round(total_return, 2),
        "annualized_return_pct": round(annualized, 2),
        "sharpe_ratio": compute_sharpe_ratio(curve, risk_free_rate=risk_free_rate),
        "max_drawdown_pct": round(max_dd, 2),
        "final_equity": round(final, 2),
        "bar_count": len(curve),
    }


def blend_equity_curves(
    curves: Mapping[str, Sequence[Mapping[str, Any]]],
    weights: Mapping[str, float],
    *,
    initial_cash: float = 100000.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
) -> BlendCurveResult:
    """Align strategy equity curves by date and compute the weighted blended curve."""
    if not curves:
        raise ValueError("没有可合成的策略净值曲线")
    normalized = normalize_blend_weights(weights, allowed=list(curves.keys()))
    by_strategy: dict[str, dict[str, float]] = {
        name: {str(p["date"]): float(p["equity"]) for p in points}
        for name, points in curves.items()
    }
    date_sets = [set(mapping.keys()) for mapping in by_strategy.values()]
    common_dates = sorted(set.intersection(*date_sets)) if date_sets else []
    blended = [
        round(sum(normalized[name] * by_strategy[name][day] for name in by_strategy), 2)
        for day in common_dates
    ]
    aligned = {name: [by_strategy[name][day] for day in common_dates] for name in by_strategy}
    return BlendCurveResult(
        normalized_weights=normalized,
        blended_metrics=_metrics_from_curve(
            blended, initial_cash=initial_cash, risk_free_rate=risk_free_rate
        ),
        dates=common_dates,
        blended_curve=blended,
        strategy_curves=aligned,
    )


def run_strategy_blend(
    bars: Sequence[BacktestBar],
    weights: Mapping[str, float],
    *,
    execution_mode: str = EXECUTION_MODEL_STATELESS,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    start=None,
    end=None,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    code: str | None = None,
    name: str | None = None,
) -> BlendBacktestResult:
    """Run each strategy on the same bars and blend aligned equity curves."""
    if execution_mode not in (EXECUTION_MODEL_STATELESS, EXECUTION_MODEL_STATEFUL):
        raise ValueError(f"不支持的 execution_mode: {execution_mode}")
    requested = normalize_blend_weights(weights)
    if len(requested) < 2:
        raise ValueError("weights 至少需要 2 个策略")
    curves: dict[str, list[dict[str, Any]]] = {}
    degraded: list[str] = []
    for strategy in requested:
        if strategy not in STRATEGY_SCHEMAS:
            raise ValueError(f"不支持的策略: {strategy}")
        params = _default_params(strategy)
        runner = (
            run_stateful_backtest if execution_mode == EXECUTION_MODEL_STATEFUL else run_backtest
        )
        result = runner(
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
            name=name,
        )
        if int(result.metrics.bar_count) < MIN_REQUIRED_BARS.get(strategy, 1):
            degraded.append(strategy)
            continue
        curves[strategy] = result.equity_curve
    if not curves:
        raise ValueError("所有策略可信日线不足，无法合成组合净值曲线")
    blended = blend_equity_curves(
        curves,
        {s: requested[s] for s in curves},
        initial_cash=initial_cash,
        risk_free_rate=risk_free_rate,
    )
    return BlendBacktestResult(
        normalized_weights=blended.normalized_weights,
        blended_metrics=blended.blended_metrics,
        dates=blended.dates,
        blended_curve=blended.blended_curve,
        strategy_curves=blended.strategy_curves,
        degraded_strategies=degraded,
        execution_model=execution_mode,
    )
