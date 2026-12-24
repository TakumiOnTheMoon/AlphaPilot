"""Phase S: pure-function strategy robustness (Walk-Forward + Monte Carlo bootstrap)."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from itertools import product
from typing import Any

from app.domain.backtest import (
    DEFAULT_PARAM_GRIDS,
    DEFAULT_RISK_FREE_RATE,
    MAX_GRID_COMBINATIONS,
    STRATEGY_SCHEMAS,
    BacktestBar,
    BacktestMetrics,
    GridSortBy,
    StrategyName,
    compute_sharpe_ratio,
    run_backtest,
    validate_backtest_params,
    validate_fee_model,
    validate_market_rules,
)
from app.domain.quality import is_point_in_time_available

ROBUSTNESS_NOTE = (
    "稳健性检验基于历史模拟行情：Walk-Forward 训练期寻优、测试期独立验证并拼接纯样本外净值；"
    "蒙特卡洛使用固定随机种子对历史日收益有放回重抽样。仅用于研究辅助，不构成投资建议或收益保证。"
)
DEFAULT_MONTE_CARLO_PATHS = 500
DEFAULT_MONTE_CARLO_SEED = 42
MAX_MONTE_CARLO_PATHS = 5000
MAX_MONTE_CARLO_HORIZON = 2000
MIN_MONTE_CARLO_PATHS = 2
EPS = 1e-9


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = q * (len(sorted_values) - 1)
    lower = math.floor(pos)
    upper = math.ceil(pos)
    if lower == upper:
        return float(sorted_values[lower])
    frac = pos - lower
    return float(sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * frac)


@dataclass
class WalkForwardWindow:
    """One rolling train/test window (IS grid selection then OOS evaluation)."""

    window_index: int
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    best_params: dict[str, Any]
    in_sample_metrics: BacktestMetrics
    oos_metrics: BacktestMetrics
    oos_degradation_pct: float = 0.0
    is_candidates_evaluated: int = 0
    is_skipped_invalid: int = 0


@dataclass
class WalkForwardResult:
    strategy: str
    train_days: int
    test_days: int
    step_days: int
    sort_by: str
    window_count: int
    windows: list[WalkForwardWindow] = field(default_factory=list)
    oos_equity_curve: list[dict[str, Any]] = field(default_factory=list)
    oos_metrics: dict[str, Any] = field(default_factory=dict)
    avg_is_return_pct: float = 0.0
    avg_oos_return_pct: float = 0.0
    avg_is_sharpe: float = 0.0
    avg_oos_sharpe: float = 0.0
    avg_degradation_pct: float = 0.0
    avg_degradation_rate_pct: float = 0.0
    market_rules: dict[str, Any] = field(default_factory=dict)
    fee_model: dict[str, Any] = field(default_factory=dict)
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str = ROBUSTNESS_NOTE


@dataclass(frozen=True)
class FanPoint:
    index: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


@dataclass
class MonteCarloResult:
    n_paths: int = 0
    seed: int = DEFAULT_MONTE_CARLO_SEED
    sample_size: int = 0
    horizon: int = 0
    initial_equity: float = 100000.0
    percentiles: list[float] = field(default_factory=lambda: [5.0, 25.0, 50.0, 75.0, 95.0])
    fan_curve: list[FanPoint] = field(default_factory=list)
    terminal_percentiles: dict[str, float] = field(default_factory=dict)
    max_drawdown_percentiles: dict[str, float] = field(default_factory=dict)
    extreme_max_drawdown_pct: float = 0.0
    tail_survival_probability: float = 0.0
    loss_probability: float = 0.0
    notice: str = ROBUSTNESS_NOTE


def _trusted_bars(bars: Sequence[BacktestBar]) -> list[BacktestBar]:
    out: list[BacktestBar] = []
    for bar in bars:
        if bar.quality_status != "ok" or bar.is_conflict or bar.disclosed_at is None:
            continue
        if not is_point_in_time_available(
            bar.disclosed_at,
            bar.business_time or bar.trade_date,
            datetime.combine(bar.trade_date, time(9, 0), tzinfo=UTC),
        ):
            continue
        out.append(bar)
    out.sort(key=lambda b: (b.trade_date, b.id))
    return out


def _grid_combos(
    strategy: str, param_grid: Mapping[str, Sequence[Any]] | None, max_combinations: int
) -> tuple[list[dict[str, Any]], int]:
    schema = tuple(STRATEGY_SCHEMAS[strategy]["parameters"].keys())
    grid: dict[str, list[Any]] = (
        {k: list(v) for k, v in DEFAULT_PARAM_GRIDS[strategy].items()}
        if param_grid is None
        else {k: list(v) for k, v in param_grid.items()}
    )
    unknown = set(grid) - set(schema)
    if unknown:
        raise ValueError(f"策略 {strategy} 不支持网格参数: {', '.join(sorted(unknown))}")
    if not grid:
        raise ValueError("参数网格不能为空")
    for key in schema:
        grid.setdefault(key, [STRATEGY_SCHEMAS[strategy]["parameters"][key]["default"]])
    for key in schema:
        values = grid.get(key) or []
        if len(values) == 0:
            raise ValueError(f"网格参数 {key} 必须是非空列表")
        if len(values) > MAX_GRID_COMBINATIONS:
            raise ValueError(f"网格参数 {key} 取值过多（上限 {MAX_GRID_COMBINATIONS}）")
    total = 1
    for key in schema:
        total *= len(grid[key])
    if total > max_combinations:
        raise ValueError(f"参数组合 {total} 超过上限 {max_combinations}，请缩小候选网格")
    valid: list[dict[str, Any]] = []
    invalid = 0
    for combo in product(*(grid[k] for k in schema)):
        params = dict(zip(schema, combo, strict=True))
        try:
            validate_backtest_params(strategy, params)
        except ValueError:
            invalid += 1
            continue
        valid.append(params)
    if not valid:
        raise ValueError("没有有效的参数组合（全部被过滤）")
    return valid, invalid


def _pick_best(
    candidates: list[tuple[dict[str, Any], BacktestMetrics]], sort_by: str
) -> tuple[dict[str, Any], BacktestMetrics]:
    def key(item: tuple[dict[str, Any], BacktestMetrics]) -> tuple[Any, ...]:
        params, m = item
        pkey = tuple(sorted((k, float(v)) for k, v in params.items()))
        if sort_by == GridSortBy.IN_SAMPLE_SHARPE.value:
            return (-m.sharpe_ratio, -m.total_return_pct, -m.annualized_return_pct, pkey)
        if sort_by == GridSortBy.IN_SAMPLE_CALMAR.value:
            return (-m.calmar_ratio, -m.total_return_pct, -m.annualized_return_pct, pkey)
        return (-m.total_return_pct, -m.annualized_return_pct, -m.sharpe_ratio, pkey)

    return sorted(candidates, key=key)[0]


def _curve_metrics(curve: Sequence[Mapping[str, Any]], initial_equity: float) -> dict[str, Any]:
    equities = [float(p["equity"]) for p in curve if p.get("equity") is not None]
    if not equities:
        return {
            "total_return_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "final_equity": round(initial_equity, 2),
            "bar_count": 0,
        }
    peak = 0.0
    max_dd = 0.0
    for value in equities:
        peak = max(peak, value)
        if peak > 0:
            max_dd = max(max_dd, (peak - value) / peak * 100.0)
    final = equities[-1]
    total = (final - initial_equity) / initial_equity * 100.0 if initial_equity > 0 else 0.0
    return {
        "total_return_pct": round(total, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe_ratio": compute_sharpe_ratio(equities),
        "final_equity": round(final, 2),
        "bar_count": len(equities),
    }


def run_walk_forward(
    bars: Sequence[BacktestBar],
    *,
    strategy: str,
    param_grid: Mapping[str, Sequence[Any]] | None = None,
    train_days: int = 40,
    test_days: int = 10,
    step_days: int = 10,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
    sort_by: str = GridSortBy.IN_SAMPLE_TOTAL_RETURN.value,
    max_combinations: int = MAX_GRID_COMBINATIONS,
) -> WalkForwardResult:
    """Rolling walk-forward analysis with strict train/test separation (no lookahead)."""
    if strategy not in {StrategyName.MA_CROSS.value, StrategyName.MOMENTUM.value}:
        raise ValueError(f"不支持的策略: {strategy}")
    if sort_by not in {v.value for v in GridSortBy}:
        raise ValueError(f"不支持的 sort_by: {sort_by}")
    if train_days < 2 or test_days < 1 or step_days < 1:
        raise ValueError("train_days 必须 >= 2，test_days/step_days 必须 >= 1")
    if initial_cash <= 0 or fee_rate < 0 or slippage_bps < 0:
        raise ValueError("initial_cash 必须 > 0，fee_rate/slippage_bps 不能为负")
    if not (0.0 <= risk_free_rate <= 1.0):
        raise ValueError("risk_free_rate 必须在 [0, 1] 之间")
    rules = validate_market_rules(
        market_rules, code=code, exchange=exchange, security_type=security_type, name=name
    )
    fees = validate_fee_model(fee_model, fee_rate=fee_rate, slippage_bps=slippage_bps)
    combos, invalid = _grid_combos(strategy, param_grid, max_combinations)
    trusted = _trusted_bars(bars)
    if len(trusted) < train_days + test_days:
        raise ValueError(
            f"可用行情 {len(trusted)} 条不足以切分 train_days={train_days} + test_days={test_days}"
        )
    windows: list[WalkForwardWindow] = []
    stitched: list[dict[str, Any]] = []
    last_date: str | None = None
    next_start = 0
    current_equity = float(initial_cash)
    while next_start + train_days + test_days <= len(trusted):
        train_slice = trusted[next_start : next_start + train_days]
        test_slice = trusted[next_start + train_days : next_start + train_days + test_days]
        train_start, train_end = train_slice[0].trade_date, train_slice[-1].trade_date
        test_start, test_end = test_slice[0].trade_date, test_slice[-1].trade_date
        candidates: list[tuple[dict[str, Any], BacktestMetrics]] = []
        for params in combos:
            res_is = run_backtest(
                train_slice,
                strategy=strategy,
                params=params,
                initial_cash=initial_cash,
                fee_rate=fee_rate,
                slippage_bps=slippage_bps,
                risk_free_rate=risk_free_rate,
                start=train_start,
                end=train_end,
                data_source=data_source,
                market_rules=market_rules,
                fee_model=fee_model,
                code=code,
                exchange=exchange,
                security_type=security_type,
                name=name,
            )
            candidates.append((res_is.params, res_is.metrics))
        best_params, best_is = _pick_best(candidates, sort_by)
        res_oos = run_backtest(
            test_slice,
            strategy=strategy,
            params=best_params,
            initial_cash=initial_cash,
            fee_rate=fee_rate,
            slippage_bps=slippage_bps,
            risk_free_rate=risk_free_rate,
            start=test_start,
            end=test_end,
            data_source=data_source,
            market_rules=market_rules,
            fee_model=fee_model,
            code=code,
            exchange=exchange,
            security_type=security_type,
            name=name,
        )
        windows.append(
            WalkForwardWindow(
                window_index=len(windows) + 1,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                best_params=best_params,
                in_sample_metrics=best_is,
                oos_metrics=res_oos.metrics,
                oos_degradation_pct=round(
                    best_is.total_return_pct - res_oos.metrics.total_return_pct, 2
                ),
                is_candidates_evaluated=len(candidates),
                is_skipped_invalid=invalid,
            )
        )
        scale = current_equity / float(initial_cash) if initial_cash > 0 else 1.0
        window_last = current_equity
        for point in res_oos.equity_curve:
            day = str(point["date"])
            if last_date is not None and day <= last_date:
                continue
            equity = round(float(point["equity"]) * scale, 2)
            stitched.append({"date": day, "equity": equity, "window": len(windows)})
            last_date = day
            window_last = equity
        current_equity = window_last
        next_start += step_days
    if not windows:
        raise ValueError("没有可执行的 Walk-Forward 窗口（请调整 train_days/test_days/step_days）")
    n = len(windows)
    avg_is = round(sum(w.in_sample_metrics.total_return_pct for w in windows) / n, 2)
    avg_oos = round(sum(w.oos_metrics.total_return_pct for w in windows) / n, 2)
    rates: list[float] = []
    for w in windows:
        is_ret = w.in_sample_metrics.total_return_pct
        if abs(is_ret) > EPS:
            rates.append((is_ret - w.oos_metrics.total_return_pct) / abs(is_ret) * 100.0)
    return WalkForwardResult(
        strategy=strategy,
        train_days=train_days,
        test_days=test_days,
        step_days=step_days,
        sort_by=sort_by,
        window_count=n,
        windows=windows,
        oos_equity_curve=stitched,
        oos_metrics=_curve_metrics(stitched, initial_cash),
        avg_is_return_pct=avg_is,
        avg_oos_return_pct=avg_oos,
        avg_is_sharpe=round(sum(w.in_sample_metrics.sharpe_ratio for w in windows) / n, 2),
        avg_oos_sharpe=round(sum(w.oos_metrics.sharpe_ratio for w in windows) / n, 2),
        avg_degradation_pct=round(avg_is - avg_oos, 2),
        avg_degradation_rate_pct=round(sum(rates) / len(rates), 2) if rates else 0.0,
        market_rules=rules,
        fee_model=fees,
        risk_free_rate=risk_free_rate,
        notice=ROBUSTNESS_NOTE,
    )


def _empty_monte_carlo(seed: int, horizon: int, initial_equity: float) -> MonteCarloResult:
    return MonteCarloResult(
        n_paths=0,
        seed=seed,
        sample_size=0,
        horizon=horizon,
        initial_equity=round(initial_equity, 2),
        notice=ROBUSTNESS_NOTE,
    )


def run_monte_carlo(
    returns_pct: Sequence[float],
    *,
    initial_equity: float = 100000.0,
    n_paths: int = DEFAULT_MONTE_CARLO_PATHS,
    seed: int = DEFAULT_MONTE_CARLO_SEED,
    horizon: int | None = None,
) -> MonteCarloResult:
    """Fixed-seed bootstrap stress test over historical daily simple returns (percent)."""
    if initial_equity <= 0:
        raise ValueError("initial_equity 必须 > 0")
    if not isinstance(n_paths, int) or isinstance(n_paths, bool):
        raise ValueError("n_paths 必须是整数")
    if n_paths < MIN_MONTE_CARLO_PATHS or n_paths > MAX_MONTE_CARLO_PATHS:
        raise ValueError(f"n_paths 必须在 {MIN_MONTE_CARLO_PATHS}~{MAX_MONTE_CARLO_PATHS} 之间")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed 必须是整数")
    cleaned: list[float] = []
    for raw in returns_pct:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            cleaned.append(max(value, -99.9999))
    steps = len(cleaned) if horizon is None else int(horizon)
    if steps < 1 or steps > MAX_MONTE_CARLO_HORIZON:
        raise ValueError(f"模拟期数 horizon 必须在 1~{MAX_MONTE_CARLO_HORIZON} 之间")
    if not cleaned:
        return _empty_monte_carlo(seed, steps, initial_equity)

    rng = random.Random(seed)
    n_returns = len(cleaned)
    # Equity paths include t=0 initial point; draw `steps` returns with replacement.
    equity_by_step: list[list[float]] = [[initial_equity] * n_paths] + [[] for _ in range(steps)]
    terminal: list[float] = []
    max_drawdowns: list[float] = []
    for _ in range(n_paths):
        equity = initial_equity
        peak = initial_equity
        worst_dd = 0.0
        # Generate this path step-by-step and append to per-step buckets.
        for t in range(1, steps + 1):
            ret = cleaned[rng.randrange(n_returns)]
            equity = max(0.0, equity * (1.0 + ret / 100.0))
            equity_by_step[t].append(equity)
            peak = max(peak, equity)
            if peak > 0:
                worst_dd = max(worst_dd, (peak - equity) / peak * 100.0)
        terminal.append(equity)
        max_drawdowns.append(worst_dd)

    fan_curve: list[FanPoint] = []
    for t in range(steps + 1):
        column = equity_by_step[t]
        sorted_col = sorted(column)
        fan_curve.append(
            FanPoint(
                index=t,
                p5=round(_percentile(sorted_col, 0.05), 2),
                p25=round(_percentile(sorted_col, 0.25), 2),
                p50=round(_percentile(sorted_col, 0.50), 2),
                p75=round(_percentile(sorted_col, 0.75), 2),
                p95=round(_percentile(sorted_col, 0.95), 2),
            )
        )
    sorted_terminal = sorted(terminal)
    sorted_dd = sorted(max_drawdowns)
    terminal_percentiles = {
        "p5": round(_percentile(sorted_terminal, 0.05), 2),
        "p25": round(_percentile(sorted_terminal, 0.25), 2),
        "p50": round(_percentile(sorted_terminal, 0.50), 2),
        "p75": round(_percentile(sorted_terminal, 0.75), 2),
        "p95": round(_percentile(sorted_terminal, 0.95), 2),
    }
    dd_percentiles = {
        "p50": round(_percentile(sorted_dd, 0.50), 2),
        "p75": round(_percentile(sorted_dd, 0.75), 2),
        "p95": round(_percentile(sorted_dd, 0.95), 2),
    }
    survivors = sum(1 for value in terminal if value >= initial_equity - EPS)
    return MonteCarloResult(
        n_paths=n_paths,
        seed=seed,
        sample_size=n_returns,
        horizon=steps,
        initial_equity=round(initial_equity, 2),
        fan_curve=fan_curve,
        terminal_percentiles=terminal_percentiles,
        max_drawdown_percentiles=dd_percentiles,
        extreme_max_drawdown_pct=dd_percentiles["p95"],
        tail_survival_probability=round(survivors / n_paths, 4),
        loss_probability=round(1.0 - survivors / n_paths, 4),
        notice=ROBUSTNESS_NOTE,
    )
