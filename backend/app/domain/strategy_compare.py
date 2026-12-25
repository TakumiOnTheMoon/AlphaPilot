"""Phase X: pure-function multi-strategy comparison on a single symbol (DB-free).

Runs the full whitelisted strategy library on one symbol's bars (same date range / fee model /
market rules) and surfaces per-strategy metrics alongside an explicit execution-model caveat.

All five strategies are **stateless target-weight** functions (1=long, 0=flat) evaluated at
T close with a T+1 open fill. ``turtle_breakout`` and ``rsi_reversion`` approximate a held
position statelessly (see their ``caveat`` text) — surfaced to avoid over-reading the results.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.backtest import (
    DEFAULT_PARAM_GRIDS,
    DEFAULT_RISK_FREE_RATE,
    STRATEGY_SCHEMAS,
    BacktestBar,
    BacktestResult,
    StrategyName,
    run_backtest,
)
from app.domain.backtest_stateful import (
    EXECUTION_MODEL_STATEFUL,
    STATEFUL_NOTICE,
    run_stateful_backtest,
)
from app.domain.latest_signals import MIN_REQUIRED_BARS

STRATEGY_COMPARE_NOTE = (
    "多策略同标的横向对比：在相同标的/区间/费用与 A 股规则下逐策略确定性回测；"
    "全部策略为无状态目标仓位（T 收盘信号 / T+1 开盘成交），仅用于研究辅助，不构成投资建议。"
)

EXECUTION_MODEL_STATELESS = "stateless_target_weight"

STRATEGY_CAVEATS: dict[str, str] = {
    StrategyName.MA_CROSS.value: "双均线交叉：快线上穿慢线满仓、下穿清仓（无状态目标仓位）。",
    StrategyName.MOMENTUM.value: "N 日动量突破：过去 N 日涨幅达阈值满仓，否则清仓（无状态目标仓位）。",
    StrategyName.BOLLINGER_REVERSION.value: (
        "布林带均值回归：收盘跌破下轨买入、回升中轨卖出（无状态目标仓位）。"
    ),
    StrategyName.TURTLE_BREAKOUT.value: (
        "海龟通道突破：无状态近似持仓——近 exit_window 内出现突破前 N 日最高价且未跌破前 M 日最低价即视为多头，"
        "非跨 bar 持仓状态机。"
    ),
    StrategyName.RSI_REVERSION.value: (
        "RSI 超买超卖：无状态近似——近期下探超卖且未达超买即视为多头，非跨 bar 拐头状态机。"
    ),
}

DEFAULT_STRATEGY_ORDER: tuple[str, ...] = (
    StrategyName.MA_CROSS.value,
    StrategyName.MOMENTUM.value,
    StrategyName.BOLLINGER_REVERSION.value,
    StrategyName.TURTLE_BREAKOUT.value,
    StrategyName.RSI_REVERSION.value,
)


@dataclass
class StrategyConfig:
    strategy: str
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class StrategyCompareRow:
    strategy: str
    label: str
    params: dict[str, Any]
    execution_model: str
    caveat: str
    metrics: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    status: str = "ok"  # ok | insufficient_data


@dataclass
class StrategyCompareResult:
    security_id: int
    code: str | None
    name: str | None
    rows: list[StrategyCompareRow]
    best_sharpe: str | None
    lowest_drawdown: str | None
    execution_model: str = EXECUTION_MODEL_STATELESS
    note: str = STRATEGY_COMPARE_NOTE
    best_sharpe_strategy: str | None = None
    lowest_drawdown_strategy: str | None = None


def _default_params(strategy: str) -> dict[str, Any]:
    """Default single-run params for a strategy (first value of each default grid axis)."""
    schema = STRATEGY_SCHEMAS[strategy]["parameters"]
    grid = DEFAULT_PARAM_GRIDS.get(strategy, {})
    out: dict[str, Any] = {}
    for key, spec in schema.items():
        if key in grid and grid[key]:
            out[key] = grid[key][0]
        else:
            out[key] = spec["default"]
    return out


def default_strategy_configs(strategies: Sequence[str] | None = None) -> list[StrategyConfig]:
    names = list(strategies) if strategies else list(DEFAULT_STRATEGY_ORDER)
    return [StrategyConfig(strategy=name, params=_default_params(name)) for name in names]


def _row_from_result(
    strategy: str,
    params: Mapping[str, Any],
    result: BacktestResult,
    *,
    execution_model: str = EXECUTION_MODEL_STATELESS,
) -> StrategyCompareRow:
    from dataclasses import asdict

    metrics = asdict(result.metrics)
    required = MIN_REQUIRED_BARS.get(strategy, 1)
    status = "insufficient_data" if int(metrics.get("bar_count") or 0) < required else "ok"
    return StrategyCompareRow(
        strategy=strategy,
        label=str(STRATEGY_SCHEMAS[strategy].get("label") or strategy),
        params=dict(result.params),
        execution_model=execution_model,
        caveat=(
            STATEFUL_NOTICE
            if execution_model == EXECUTION_MODEL_STATEFUL
            else STRATEGY_CAVEATS.get(strategy, "")
        ),
        metrics=metrics,
        equity_curve=list(result.equity_curve),
        trades=[asdict(t) for t in result.trades],
        status=status,
    )


def _insufficient_row(
    strategy: str, params: Mapping[str, Any], execution_model: str
) -> StrategyCompareRow:
    from dataclasses import asdict

    from app.domain.backtest import BacktestMetrics

    return StrategyCompareRow(
        strategy=strategy,
        label=str(STRATEGY_SCHEMAS[strategy].get("label") or strategy),
        params=dict(params),
        execution_model=execution_model,
        caveat="可信日线不足以计算该策略默认参数，已跳过（不影响其余策略）",
        metrics=asdict(BacktestMetrics()),
        equity_curve=[],
        trades=[],
        status="insufficient_data",
    )


def compare_strategies_pure(
    bars: Sequence[BacktestBar],
    *,
    configs: Sequence[StrategyConfig] | None = None,
    security_id: int = 0,
    code: str | None = None,
    name: str | None = None,
    start=None,
    end=None,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    execution_model: str = EXECUTION_MODEL_STATELESS,
    tolerate_insufficient_data: bool = False,
    sort_by_sharpe: bool = False,
) -> StrategyCompareResult:
    """Run each configured strategy on the same bars (stateless or strict stateful)."""
    if execution_model not in (EXECUTION_MODEL_STATELESS, EXECUTION_MODEL_STATEFUL):
        raise ValueError(f"不支持的 execution_model: {execution_model}")
    active = list(configs) if configs else default_strategy_configs()
    if not active:
        active = default_strategy_configs()
    rows: list[StrategyCompareRow] = []
    for cfg in active:
        if cfg.strategy not in STRATEGY_SCHEMAS:
            raise ValueError(f"不支持的策略: {cfg.strategy}")
        try:
            runner = (
                run_stateful_backtest
                if execution_model == EXECUTION_MODEL_STATEFUL
                else run_backtest
            )
            result = runner(
                list(bars),
                strategy=cfg.strategy,
                params=dict(cfg.params),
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
        except ValueError:
            if not tolerate_insufficient_data:
                raise
            rows.append(_insufficient_row(cfg.strategy, cfg.params, execution_model))
            continue
        row = _row_from_result(cfg.strategy, cfg.params, result, execution_model=execution_model)
        if row.status == "insufficient_data" and not tolerate_insufficient_data:
            raise ValueError(f"{cfg.strategy} 可信日线不足以计算默认参数")
        rows.append(row)

    if sort_by_sharpe:
        rows.sort(
            key=lambda r: (
                float(r.metrics["sharpe_ratio"])
                if r.status == "ok" and r.metrics.get("sharpe_ratio") is not None
                else float("-inf"),
                r.strategy,
            ),
            reverse=True,
        )

    ok_rows = [r for r in rows if r.status == "ok"]
    best_sharpe: str | None = None
    lowest_drawdown: str | None = None
    if ok_rows:
        best_sharpe = max(
            ok_rows, key=lambda r: float(r.metrics.get("sharpe_ratio") or 0.0)
        ).strategy
        lowest_drawdown = min(
            ok_rows, key=lambda r: float(r.metrics.get("max_drawdown_pct") or 0.0)
        ).strategy
    note = STATEFUL_NOTICE if execution_model == EXECUTION_MODEL_STATEFUL else STRATEGY_COMPARE_NOTE
    return StrategyCompareResult(
        security_id=security_id,
        code=code,
        name=name,
        rows=rows,
        best_sharpe=best_sharpe,
        lowest_drawdown=lowest_drawdown,
        execution_model=execution_model,
        note=note,
        best_sharpe_strategy=best_sharpe,
        lowest_drawdown_strategy=lowest_drawdown,
    )


def compare_strategies_on_symbol(
    bars: Sequence[BacktestBar],
    **kwargs,
) -> StrategyCompareResult:
    """Backward-compatible wrapper (stateless, strict when data is insufficient)."""
    return compare_strategies_pure(bars, **kwargs)
