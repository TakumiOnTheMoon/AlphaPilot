"""F06: pure-function latest 5-strategy target signal summary on trusted daily bars.

Reuses the deterministic ``generate_signal`` logic from ``app.domain.backtest`` with default
parameters. Read-only research aid: never trades, never writes `ledger_transactions`, and
returns ``insufficient_data`` when a strategy cannot be computed from available bars.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.backtest import (
    SIMULATION_NOTICE,
    STRATEGY_SCHEMAS,
    StrategyName,
    _bollinger_bands,
    _rsi_series,
    generate_signal,
)
from app.domain.backtest_stateful import _stateful_signal

SIGNAL_ORDER: tuple[str, ...] = tuple(name.value for name in StrategyName)

# Minimum trusted bars required by each strategy's default parameters.
MIN_REQUIRED_BARS: dict[str, int] = {
    StrategyName.MA_CROSS.value: int(
        STRATEGY_SCHEMAS[StrategyName.MA_CROSS.value]["parameters"]["slow_window"]["default"]
    ),
    StrategyName.MOMENTUM.value: int(
        STRATEGY_SCHEMAS[StrategyName.MOMENTUM.value]["parameters"]["lookback_window"]["default"]
    )
    + 1,
    StrategyName.BOLLINGER_REVERSION.value: int(
        STRATEGY_SCHEMAS[StrategyName.BOLLINGER_REVERSION.value]["parameters"]["window"]["default"]
    ),
    StrategyName.TURTLE_BREAKOUT.value: int(
        STRATEGY_SCHEMAS[StrategyName.TURTLE_BREAKOUT.value]["parameters"]["entry_window"][
            "default"
        ]
    )
    + 1,
    StrategyName.RSI_REVERSION.value: int(
        STRATEGY_SCHEMAS[StrategyName.RSI_REVERSION.value]["parameters"]["rsi_window"]["default"]
    )
    + 1,
}

LATEST_SIGNALS_NOTICE = (
    "仅基于最新可信日线与各策略默认参数计算的目标仓位状态（long/flat），"
    "用于研究速览；不构成买卖指令或收益保证，不接入券商交易，也不写入真实账本。" + SIMULATION_NOTICE
)


@dataclass(frozen=True)
class SignalBar:
    """Minimal point-in-time OHLC input required for latest signal calculation."""

    trade_date: str
    close: float
    high: float
    low: float


@dataclass(frozen=True)
class StrategySignalOut:
    strategy: str
    label: str
    status: str  # long | flat | insufficient_data
    target_exposure: int | None
    description: str
    required_bars: int
    available_bars: int


@dataclass(frozen=True)
class LatestSignalsOut:
    symbol: str
    as_of_date: str | None
    data_source: str | None
    items: list[StrategySignalOut]
    execution_mode: str = "stateless"
    notice: str = LATEST_SIGNALS_NOTICE


def _default_params(strategy: str) -> dict[str, float | int]:
    return {key: spec["default"] for key, spec in STRATEGY_SCHEMAS[strategy]["parameters"].items()}


def _describe(
    strategy: str,
    params: dict[str, float | int],
    closes: list[float],
    highs: list[float],
    lows: list[float],
    target: int,
) -> str:
    """Short, factual Chinese explanation derived from the same visible bars."""
    status_word = "目标多头" if target == 1 else "目标空仓"
    if strategy == StrategyName.MA_CROSS.value:
        fast = int(params["fast_window"])
        slow = int(params["slow_window"])
        fast_ma = sum(closes[-fast:]) / fast
        slow_ma = sum(closes[-slow:]) / slow
        relation = "快线高于慢线" if fast_ma > slow_ma else "快线未高于慢线"
        return f"MA{fast}={fast_ma:.2f}，MA{slow}={slow_ma:.2f}，{relation}，{status_word}"
    if strategy == StrategyName.MOMENTUM.value:
        lookback = int(params["lookback_window"])
        threshold = float(params["threshold_pct"])
        base = closes[-lookback - 1]
        change_pct = (closes[-1] - base) / base * 100 if base > 0 else 0.0
        relation = "达到" if change_pct >= threshold else "未达"
        return f"{lookback} 日涨幅 {change_pct:+.2f}%（阈值 {threshold:.1f}%），{relation}阈值，{status_word}"
    if strategy == StrategyName.BOLLINGER_REVERSION.value:
        bands = _bollinger_bands(closes, int(params["window"]), float(params["num_std"]))
        if bands is None:
            return f"布林带数据不足，{status_word}"
        mid, _upper, lower = bands
        relation = "低于下轨" if closes[-1] < lower else "未跌破下轨"
        return f"收盘 {closes[-1]:.2f} {relation} {lower:.2f}（中轨 {mid:.2f}），{status_word}"
    if strategy == StrategyName.TURTLE_BREAKOUT.value:
        entry = int(params["entry_window"])
        exit_w = int(params["exit_window"])
        prior_low = min(lows[-exit_w - 1 : -1])
        relation = (
            f"未跌破前 {exit_w} 日低点 {prior_low:.2f} 且近期有突破"
            if target == 1
            else f"已跌破前 {exit_w} 日低点 {prior_low:.2f} 或未见有效突破"
        )
        return f"前 {entry} 日通道：{relation}，{status_word}"
    if strategy == StrategyName.RSI_REVERSION.value:
        period = int(params["rsi_window"])
        series = _rsi_series(closes, period)
        rsi = series[-1] if series else 0.0
        oversold = float(params["oversold"])
        overbought = float(params["overbought"])
        relation = (
            f"RSI({period})={rsi:.1f} 处于超卖/持有区（超买 {overbought:.0f}）"
            if target == 1
            else f"RSI({period})={rsi:.1f} 未进入超卖或已达超买（超卖 {oversold:.0f}）"
        )
        return f"{relation}，{status_word}"
    return f"默认参数当前目标：{status_word}"


def _stateful_final_position(
    strategy: str,
    params: dict[str, float | int],
    closes: list[float],
    highs: list[float],
    lows: list[float],
) -> bool:
    """Replay the strict per-bar state machine and return the final carried position."""
    in_position = False
    for idx in range(len(closes)):
        action = _stateful_signal(
            strategy,
            params,
            closes[: idx + 1],
            highs[: idx + 1],
            lows[: idx + 1],
            in_position,
        )
        if action is None:
            continue
        if action[0] == "ENTRY":
            in_position = True
        elif action[0] == "EXIT":
            in_position = False
    return in_position


def compute_latest_signals(
    symbol: str, bars: list[SignalBar], *, execution_mode: str = "stateless"
) -> LatestSignalsOut:
    """Compute all 5 default-parameter strategy signals from ascending trusted bars."""
    if execution_mode not in ("stateless", "stateful_event"):
        raise ValueError(f"不支持的 execution_mode: {execution_mode}")
    closes = [float(b.close) for b in bars]
    highs = [float(b.high) for b in bars]
    lows = [float(b.low) for b in bars]
    available = len(closes)
    items: list[StrategySignalOut] = []
    for strategy in SIGNAL_ORDER:
        params = _default_params(strategy)
        required = MIN_REQUIRED_BARS[strategy]
        label = str(STRATEGY_SCHEMAS[strategy]["label"])
        if available < required:
            items.append(
                StrategySignalOut(
                    strategy=strategy,
                    label=label,
                    status="insufficient_data",
                    target_exposure=None,
                    description=f"可信日线不足（需 {required} 根，现有 {available} 根），暂不计算",
                    required_bars=required,
                    available_bars=available,
                )
            )
            continue
        if execution_mode == "stateful_event":
            target = 1 if _stateful_final_position(strategy, params, closes, highs, lows) else 0
        else:
            target = int(
                generate_signal(strategy, params, closes, visible_highs=highs, visible_lows=lows)
            )
        items.append(
            StrategySignalOut(
                strategy=strategy,
                label=label,
                status="long" if target == 1 else "flat",
                target_exposure=target,
                description=_describe(strategy, params, closes, highs, lows, target),
                required_bars=required,
                available_bars=available,
            )
        )
    return LatestSignalsOut(
        symbol=symbol,
        as_of_date=bars[-1].trade_date if bars else None,
        data_source=None,
        items=items,
        execution_mode=execution_mode,
    )


@dataclass(frozen=True)
class SignalMatrixInput:
    symbol: str
    bars: list[SignalBar]
    code: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class SignalMatrixRow:
    symbol: str
    code: str | None
    name: str | None
    as_of_date: str | None
    signals: list[StrategySignalOut]
    long_count: int
    flat_count: int
    insufficient_count: int


@dataclass(frozen=True)
class SignalMatrixResult:
    execution_mode: str
    items: list[SignalMatrixRow]
    total_symbols: int
    total_long: int
    total_flat: int
    total_insufficient: int
    notice: str = LATEST_SIGNALS_NOTICE


def compute_signal_matrix(
    entries: Sequence[SignalMatrixInput], *, execution_mode: str = "stateless"
) -> SignalMatrixResult:
    """Aggregate 5-strategy latest signals across symbols, ranked by long resonance."""
    rows: list[SignalMatrixRow] = []
    for entry in entries:
        signals = compute_latest_signals(
            entry.symbol, entry.bars, execution_mode=execution_mode
        ).items
        long_count = sum(1 for s in signals if s.status == "long")
        flat_count = sum(1 for s in signals if s.status == "flat")
        insufficient_count = sum(1 for s in signals if s.status == "insufficient_data")
        rows.append(
            SignalMatrixRow(
                symbol=entry.symbol,
                code=entry.code,
                name=entry.name,
                as_of_date=entry.bars[-1].trade_date if entry.bars else None,
                signals=signals,
                long_count=long_count,
                flat_count=flat_count,
                insufficient_count=insufficient_count,
            )
        )
    rows.sort(key=lambda r: (-r.long_count, r.symbol))
    return SignalMatrixResult(
        execution_mode=execution_mode,
        items=rows,
        total_symbols=len(rows),
        total_long=sum(r.long_count for r in rows),
        total_flat=sum(r.flat_count for r in rows),
        total_insufficient=sum(r.insufficient_count for r in rows),
    )
