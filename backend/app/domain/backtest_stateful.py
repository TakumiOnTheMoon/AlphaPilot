"""Phase Y Stage 1: strict per-bar state-machine backtest (``execution_model="stateful_event"``).

Complements the default ``stateless_target_weight`` (target exposure recomputed from the visible
window each bar). Here a real position state is carried across bars:

- ``turtle_breakout``: enter on a close that breaks above the prior N-day high (highest high);
  stay long until a close breaks below the prior M-day low (lowest low) — a held position is
  never evicted merely because the breakout slid out of the lookback window.
- ``rsi_reversion``: enter when RSI drops to/below ``oversold``; exit when RSI rises to/above
  ``overbought``.

The engine reuses the existing A-share realism (T+1, price limits, suspension, lot size, fees,
slippage) and metric computation so numbers remain comparable with the stateless mode. It also
emits an auditable ``SimulatedFill`` log with reason codes and per-trade holding days plus
position statistics (avg holding days, max consecutive losses, profit factor, expectancy).

Pure functions only — never touches the ledger or places orders.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.domain.backtest import (
    DEFAULT_RISK_FREE_RATE,
    BacktestBar,
    BacktestResult,
    SimulatedBlock,
    SimulatedTrade,
    StrategyName,
    _bollinger_bands,
    _check_block,
    _compute_metrics,
    _execute_fill,
    _trusted_bars,
    validate_backtest_params,
    validate_fee_model,
    validate_market_rules,
)

EXECUTION_MODEL_STATELESS = "stateless_target_weight"
EXECUTION_MODEL_STATEFUL = "stateful_event"

STATEFUL_SUPPORTED: tuple[str, ...] = tuple(name.value for name in StrategyName)

# Reason codes emitted per strategy by the strict per-bar state machine.
STATEFUL_REASONS: dict[str, tuple[str, str]] = {
    StrategyName.MA_CROSS.value: ("ma_golden_cross_entry", "ma_death_cross_exit"),
    StrategyName.MOMENTUM.value: ("momentum_entry", "momentum_exit"),
    StrategyName.BOLLINGER_REVERSION.value: ("bb_lower_entry", "bb_mean_exit"),
    StrategyName.TURTLE_BREAKOUT.value: ("breakout_entry", "channel_exit"),
    StrategyName.RSI_REVERSION.value: ("rsi_oversold_entry", "rsi_overbought_exit"),
}

MAX_SIMULATED_FILLS_RETURNED = 200

STATEFUL_NOTICE = (
    "严格状态机模式（stateful_event）：逐 bar 维护真实持仓状态，持仓期内不会因指标滑窗过期被提前踢出；"
    "5 个内置策略均支持，复用 A 股 T+1/涨跌停/停牌/整手/费用撮合与指标计算。"
    "仅历史模拟研究辅助，不构成投资建议。"
)


@dataclass(frozen=True)
class SimulatedFill:
    """Auditable fill event emitted by the stateful engine."""

    date: date
    side: str  # BUY | SELL
    price: float
    quantity: int
    reason: str  # breakout_entry / channel_exit / rsi_oversold_entry / rsi_overbought_exit
    holding_days: int | None = None  # gap in trading bars from entry to this exit
    realized_pnl: float | None = None


@dataclass
class ExecutionStats:
    """Position-level statistics for the stateful engine."""

    fill_count: int = 0
    round_trips: int = 0
    avg_holding_days: float | None = None
    max_consecutive_losses: int = 0
    profit_factor: float | None = None
    expectancy: float | None = None
    win_rate_pct: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0


def compute_execution_stats(trades: Sequence[SimulatedTrade]) -> ExecutionStats:
    """Profit factor, expectancy, max consecutive losses and round-trip holding stats.

    Uses SELL trades' ``realized_pnl`` (round-trip outcomes). ``expectancy`` is the average
    realized PnL per round-trip; ``profit_factor`` = gross_profit / |gross_loss| (None when no
    losing trade so it is not artificially infinite).
    """
    sells = [t for t in trades if t.side == "SELL" and t.realized_pnl is not None]
    if not sells:
        return ExecutionStats(fill_count=len(trades), round_trips=0)
    pnls = [float(t.realized_pnl or 0.0) for t in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit = round(sum(wins), 2)
    gross_loss = round(abs(sum(losses)), 2)
    profit_factor = round(gross_profit / gross_loss, 4) if gross_loss > 0 else None
    expectancy = round(sum(pnls) / len(pnls), 2)

    # Max consecutive losses across round-trip outcomes.
    max_consec = 0
    run = 0
    for p in pnls:
        if p < 0:
            run += 1
            max_consec = max(max_consec, run)
        else:
            run = 0

    # Holding days are derived from BUY->SELL pairs (handled by the engine, see fill log).
    return ExecutionStats(
        fill_count=len(trades),
        round_trips=len(sells),
        avg_holding_days=None,
        max_consecutive_losses=max_consec,
        profit_factor=profit_factor,
        expectancy=expectancy,
        win_rate_pct=round(len(wins) / len(sells) * 100, 2),
        gross_profit=gross_profit,
        gross_loss=gross_loss,
    )


def _avg_holding_days(trades: Sequence[SimulatedTrade]) -> float | None:
    """Average calendar gap (in trading bars we approximate by date delta) over BUY->SELL pairs."""
    holding: list[int] = []
    entry_date: date | None = None
    for t in trades:
        if t.side == "BUY":
            entry_date = t.fill_date
        elif t.side == "SELL" and entry_date is not None:
            holding.append(max(0, (t.fill_date - entry_date).days))
            entry_date = None
    if not holding:
        return None
    return round(sum(holding) / len(holding), 2)


def _stateful_signal(
    strategy: str,
    params: dict[str, Any],
    visible_closes: list[float],
    visible_highs: list[float],
    visible_lows: list[float],
    in_position: bool,
) -> tuple[str, str] | None:
    """Return (action, reason) where action is "ENTRY" or "EXIT", or None to hold.

    Carries a real boolean position state across bars so a held position is never evicted
    merely because the indicator window slid (strict state-machine semantics).
    """
    from app.domain.backtest import _rsi_series

    if strategy == StrategyName.MA_CROSS.value:
        fast, slow = int(params["fast_window"]), int(params["slow_window"])
        if len(visible_closes) < slow:
            return None
        fast_ma = sum(visible_closes[-fast:]) / fast
        slow_ma = sum(visible_closes[-slow:]) / slow
        if not in_position:
            if fast_ma > slow_ma:
                return ("ENTRY", "ma_golden_cross_entry")
            return None
        if fast_ma <= slow_ma:
            return ("EXIT", "ma_death_cross_exit")
        return None

    if strategy == StrategyName.MOMENTUM.value:
        lookback = int(params["lookback_window"])
        threshold = float(params["threshold_pct"])
        if len(visible_closes) < lookback + 1:
            return None
        base = visible_closes[-lookback - 1]
        if base <= 0:
            return None
        change_pct = (visible_closes[-1] - base) / base * 100.0
        if not in_position:
            if change_pct >= threshold:
                return ("ENTRY", "momentum_entry")
            return None
        # Exit when momentum drops below zero (or below the configured threshold).
        if change_pct <= 0.0:
            return ("EXIT", "momentum_exit")
        return None

    if strategy == StrategyName.BOLLINGER_REVERSION.value:
        bands = _bollinger_bands(visible_closes, int(params["window"]), float(params["num_std"]))
        if bands is None:
            return None
        mid, _upper, lower = bands
        close = visible_closes[-1]
        if not in_position:
            if close < lower:
                return ("ENTRY", "bb_lower_entry")
            return None
        # Mean reversion target: exit once the close recovers to/above the mid-band.
        if close >= mid:
            return ("EXIT", "bb_mean_exit")
        return None

    if strategy == StrategyName.TURTLE_BREAKOUT.value:
        entry_w = int(params["entry_window"])
        exit_w = int(params["exit_window"])
        n = len(visible_closes)
        if not in_position:
            if n < entry_w + 1:
                return None
            prior_high = max(visible_highs[-entry_w - 1 : -1])
            if visible_closes[-1] > prior_high:
                return ("ENTRY", "breakout_entry")
            return None
        # In position: exit only on a close below the prior M-day low (never evicted by window).
        if n < exit_w + 1:
            return None
        prior_low = min(visible_lows[-exit_w - 1 : -1])
        if visible_closes[-1] < prior_low:
            return ("EXIT", "channel_exit")
        return None

    if strategy == StrategyName.RSI_REVERSION.value:
        period = int(params["rsi_window"])
        oversold = float(params["oversold"])
        overbought = float(params["overbought"])
        series = _rsi_series(visible_closes, period)
        if series is None:
            return None
        current = series[-1]
        if not in_position:
            if current <= oversold:
                return ("ENTRY", "rsi_oversold_entry")
            return None
        if current >= overbought:
            return ("EXIT", "rsi_overbought_exit")
        return None
    raise ValueError(f"严格状态机模式暂不支持该策略: {strategy}")


def _build_simulated_fills(strategy: str, trades: Sequence[SimulatedTrade]) -> list[SimulatedFill]:
    """Convert engine trades into auditable fills with reason codes + holding days."""
    entry_reason, exit_reason = STATEFUL_REASONS[strategy]
    fills: list[SimulatedFill] = []
    entry_date: date | None = None
    for t in trades:
        if t.side == "BUY":
            entry_date = t.fill_date
            fills.append(
                SimulatedFill(
                    date=t.fill_date,
                    side="BUY",
                    price=t.fill_price,
                    quantity=t.quantity,
                    reason=entry_reason,
                    holding_days=None,
                    realized_pnl=None,
                )
            )
        else:
            holding_days = max(0, (t.fill_date - entry_date).days) if entry_date else None
            fills.append(
                SimulatedFill(
                    date=t.fill_date,
                    side="SELL",
                    price=t.fill_price,
                    quantity=t.quantity,
                    reason=exit_reason,
                    holding_days=holding_days,
                    realized_pnl=t.realized_pnl,
                )
            )
            entry_date = None
    return fills


def run_stateful_backtest(
    bars: list[BacktestBar],
    *,
    strategy: str,
    params: dict[str, Any] | None = None,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    start: date | None = None,
    end: date | None = None,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
) -> BacktestResult:
    """Replay bars with a carried position state machine (see module docstring)."""
    if strategy not in STATEFUL_SUPPORTED:
        raise ValueError(f"严格状态机模式暂不支持该策略: {strategy}")
    validated = validate_backtest_params(strategy, params or {})
    rules = validate_market_rules(
        market_rules, code=code, exchange=exchange, security_type=security_type, name=name
    )
    fees = validate_fee_model(fee_model, fee_rate=fee_rate, slippage_bps=slippage_bps)
    if initial_cash <= 0 or fee_rate < 0 or slippage_bps < 0:
        raise ValueError("initial_cash 必须 > 0，fee_rate/slippage_bps 不能为负")
    if not (0.0 <= risk_free_rate <= 1.0):
        raise ValueError("risk_free_rate 必须在 [0, 1] 之间")

    selected = _trusted_bars(bars, start=start, end=end)
    pre_filtered = sum(
        1
        for b in bars
        if (start is None or b.trade_date >= start)
        and (end is None or b.trade_date <= end)
        and b not in selected
    )

    cash = float(initial_cash)
    position = 0
    avg_cost = 0.0
    buy_date: date | None = None
    prev_close: float | None = None
    prev_date: date | None = None
    pending_action: tuple[str, str] | None = None
    in_position = False
    visible_closes: list[float] = []
    visible_highs: list[float] = []
    visible_lows: list[float] = []
    equity_curve: list[dict[str, Any]] = []
    trades: list[SimulatedTrade] = []
    blocked: list[SimulatedBlock] = []
    skipped = 0
    slip = fees["slippage_bps"] / 10000.0

    for bar in selected:
        if bar.open <= 0 or (rules["skip_suspended"] and bar.volume <= 0):
            skipped += 1
            if rules["skip_suspended"] and bar.volume <= 0 and pending_action is not None:
                side = "BUY" if pending_action[0] == "ENTRY" else "SELL"
                blocked.append(
                    SimulatedBlock(
                        reason="SUSPENDED_SKIPPED",
                        side=side,
                        signal_date=prev_date or bar.trade_date,
                        fill_date=bar.trade_date,
                        detail=f"volume={bar.volume} 无成交，跳过撮合",
                    )
                )
            continue

        if pending_action is not None:
            action, _reason_code = pending_action
            side = "BUY" if action == "ENTRY" else "SELL"
            reason, detail = _check_block(side, bar, prev_close, buy_date, rules)
            if reason:
                blocked.append(
                    SimulatedBlock(
                        reason=reason,
                        side=side,
                        signal_date=prev_date or bar.trade_date,
                        fill_date=bar.trade_date,
                        detail=detail,
                    )
                )
            else:
                before = len(trades)
                cash, position, avg_cost, buy_date = _execute_fill(
                    side=side,
                    bar=bar,
                    signal_date=prev_date or bar.trade_date,
                    cash=cash,
                    position=position,
                    avg_cost=avg_cost,
                    fees=fees,
                    slip=slip,
                    trades=trades,
                )
                if len(trades) > before:  # a fill actually happened
                    in_position = action == "ENTRY"
            pending_action = None
        prev_date = bar.trade_date

        visible_closes.append(bar.close)
        visible_highs.append(bar.high)
        visible_lows.append(bar.low)
        pending_action = _stateful_signal(
            strategy, validated, visible_closes, visible_highs, visible_lows, in_position
        )
        equity = cash + position * bar.close
        equity_curve.append(
            {
                "date": bar.trade_date.isoformat(),
                "equity": round(equity, 2),
                "cash": round(cash, 2),
                "position": position,
                "close": bar.close,
            }
        )
        prev_close = bar.close

    metrics = _compute_metrics(
        equity_curve,
        trades,
        initial_cash,
        skipped=pre_filtered + skipped,
        blocked=blocked,
        risk_free_rate=risk_free_rate,
    )
    fills = _build_simulated_fills(strategy, trades)
    stats = compute_execution_stats(trades)
    stats.avg_holding_days = _avg_holding_days(trades)
    return BacktestResult(
        strategy=strategy,
        params=validated,
        metrics=metrics,
        equity_curve=equity_curve,
        trades=trades,
        data_source=data_source,
        fee_rate=fee_rate,
        slippage_bps=slippage_bps,
        market_rules=rules,
        fee_model=fees,
        blocked_signals=blocked,
        risk_free_rate=risk_free_rate,
        execution_model=EXECUTION_MODEL_STATEFUL,
        execution_stats=stats,
        simulated_fills=fills,
    )
