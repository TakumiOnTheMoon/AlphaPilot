"""Phase Y Stage 1 DB-free tests: strict stateful_event engine vs stateless target weight."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import BacktestBar, SimulatedTrade, run_backtest
from app.domain.backtest_stateful import (
    EXECUTION_MODEL_STATEFUL,
    compute_execution_stats,
    run_stateful_backtest,
)


def _bars_from(highs: list[float], lows: list[float], closes: list[float]) -> list[BacktestBar]:
    out: list[BacktestBar] = []
    start = date(2026, 1, 1)
    for i, (hi, lo, close) in enumerate(zip(highs, lows, closes, strict=True)):
        d = date.fromordinal(start.toordinal() + i)
        out.append(
            BacktestBar(
                id=i + 1,
                trade_date=d,
                open=close,
                high=hi,
                low=lo,
                close=close,
                volume=1000,
                quality_status="ok",
                is_conflict=False,
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return out


def _make_breakout_then_hold() -> list[BacktestBar]:
    """Flat base, a breakout, then a long sideway drift (no new highs, never breaking the
    3-day low), then a drop that breaks the 3-day low.

    Stateful: buys on breakout, holds through the drift, exits only on the final drop.
    Stateless: evicts a few bars after the breakout once it slides out of the lookback window.
    """
    closes: list[float] = [10.0] * 10  # flat base
    # Breakout: close jumps above the prior 5-day high (10.0) to 12.0.
    closes += [12.0]
    # Sideways drift: no new highs (never > prior 5-day high) and never breaks prior 3-day low.
    closes += [12.0, 11.95, 12.0, 11.95, 12.0]
    # Sharp drop below the prior 3-day low -> stateful exits.
    closes += [10.5, 10.0]
    highs = [c + 0.05 for c in closes]
    lows = [c - 0.05 for c in closes]
    return _bars_from(highs, lows, closes)


TURTLE_PARAMS = {"entry_window": 5, "exit_window": 3}


def test_stateful_holds_position_while_stateless_evicts():
    bars = _make_breakout_then_hold()
    stateful = run_stateful_backtest(bars, strategy="turtle_breakout", params=TURTLE_PARAMS)
    stateless = run_backtest(bars, strategy="turtle_breakout", params=TURTLE_PARAMS)
    assert stateful.execution_model == EXECUTION_MODEL_STATEFUL

    # Stateful must produce a BUY that is held for many bars (longer than the exit window).
    buys = [f for f in stateful.simulated_fills if f.side == "BUY"]
    sells = [f for f in stateful.simulated_fills if f.side == "SELL"]
    assert len(buys) == 1
    assert buys[0].reason == "breakout_entry"
    assert len(sells) == 1
    assert sells[0].reason == "channel_exit"
    # Held across the climb -> holding days strictly larger than the stateless exit window.
    assert (
        sells[0].holding_days is not None and sells[0].holding_days > TURTLE_PARAMS["exit_window"]
    )

    # Stateless target-weight mode has no carried state and evicts sooner (more fills/trades).
    assert stateless.execution_model == "stateless_target_weight"
    stateless_buys = [t for t in stateless.trades if t.side == "BUY"]
    assert len(stateless_buys) >= 1
    # The stateful trade is held noticeably longer than the stateless round-trips.
    stateful_hold = sells[0].holding_days or 0
    stateless_holds = []
    entry = None
    for t in stateless.trades:
        if t.side == "BUY":
            entry = t.fill_date
        elif t.side == "SELL" and entry is not None:
            stateless_holds.append((t.fill_date - entry).days)
            entry = None
    assert stateless_holds and max(stateless_holds) < stateful_hold


def test_rsi_stateful_entry_exit_reason_codes():
    # Build a down-then-up series to drive RSI into oversold then overbought.
    closes = [20.0 - i * 0.5 for i in range(20)] + [10.0 + i * 0.8 for i in range(25)]
    highs = [c + 0.05 for c in closes]
    lows = [c - 0.05 for c in closes]
    bars = _bars_from(highs, lows, closes)
    params = {"rsi_window": 5, "oversold": 30.0, "overbought": 70.0}
    res = run_stateful_backtest(bars, strategy="rsi_reversion", params=params)
    reasons = {f.reason for f in res.simulated_fills}
    assert "rsi_oversold_entry" in reasons
    assert "rsi_overbought_exit" in reasons
    assert res.execution_model == EXECUTION_MODEL_STATEFUL
    assert res.execution_stats is not None


def test_stateful_supports_all_strategies():
    bars = _make_breakout_then_hold()
    res = run_stateful_backtest(bars, strategy="MA_CROSS", params={})
    assert res.execution_model == EXECUTION_MODEL_STATEFUL


def _sell(pnl: float) -> SimulatedTrade:
    return SimulatedTrade(
        side="SELL",
        signal_date=date(2026, 1, 1),
        fill_date=date(2026, 1, 2),
        fill_price=10.0,
        quantity=100,
        gross=1000.0,
        fee=1.0,
        slippage_cost=0.5,
        cash_after=1000.0,
        realized_pnl=pnl,
    )


def test_execution_stats_math():
    trades = [
        _sell(100.0),
        _sell(-40.0),
        _sell(-60.0),
        _sell(-20.0),
        _sell(80.0),
        _sell(30.0),
    ]
    stats = compute_execution_stats(trades)
    assert stats.round_trips == 6
    # gross profit = 100 + 80 + 30 = 210; gross loss = 40 + 60 + 20 = 120
    assert stats.gross_profit == pytest.approx(210.0)
    assert stats.gross_loss == pytest.approx(120.0)
    assert stats.profit_factor == pytest.approx(210.0 / 120.0, rel=1e-3)
    # expectancy = sum(pnl) / count = (100-40-60-20+80+30)/6 = 90/6 = 15
    assert stats.expectancy == pytest.approx(15.0)
    # max consecutive losses = 3 (-40, -60, -20)
    assert stats.max_consecutive_losses == 3
    assert stats.win_rate_pct == pytest.approx(50.0)


def test_execution_stats_no_losses_profit_factor_none():
    stats = compute_execution_stats([_sell(50.0), _sell(25.0)])
    assert stats.profit_factor is None
    assert stats.max_consecutive_losses == 0
