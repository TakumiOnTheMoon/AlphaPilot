"""DB-free unit tests for Phase W new strategies (bollinger / turtle / rsi reversion)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import (
    BacktestBar,
    generate_signal,
    run_backtest,
    validate_backtest_params,
)


def make_bars(
    closes: list[float], *, highs: list[float] | None = None, lows: list[float] | None = None
) -> list[BacktestBar]:
    start = date(2026, 1, 1)
    bars = []
    for idx, close in enumerate(closes):
        d = date.fromordinal(start.toordinal() + idx)
        high = highs[idx] if highs is not None else close + 0.5
        low = lows[idx] if lows is not None else close - 0.5
        bars.append(
            BacktestBar(
                id=idx + 1,
                trade_date=d,
                open=close,
                high=high,
                low=low,
                close=close,
                volume=1000,
                quality_status="ok",
                is_conflict=False,
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return bars


def test_bollinger_reversion_signal_and_empty():
    # Constant prices => zero std => lower band == mid == close; never strictly below -> flat.
    flat = [10.0] * 25
    assert generate_signal("bollinger_reversion", {"window": 20, "num_std": 2.0}, flat) == 0
    # Insufficient data (shorter than window) -> flat, no crash.
    assert generate_signal("bollinger_reversion", {"window": 20, "num_std": 2.0}, [10.0] * 5) == 0
    # Sharp dislocation below the lower band -> long.
    dislocated = [10.0] * 19 + [5.0]
    assert generate_signal("bollinger_reversion", {"window": 20, "num_std": 2.0}, dislocated) == 1
    # Recovery back near the mean -> flat.
    recovered = [10.0] * 19 + [10.0]
    assert generate_signal("bollinger_reversion", {"window": 20, "num_std": 2.0}, recovered) == 0


def test_bollinger_reversion_runs_backtest():
    # Long dislocations then recovery produce at least one fill through the shared engine.
    closes = [10.0] * 20 + [4.0, 4.2, 4.5, 9.8, 10.0, 10.0]
    res = run_backtest(
        make_bars(closes),
        strategy="bollinger_reversion",
        params={"window": 10, "num_std": 2.0},
    )
    assert res.strategy == "bollinger_reversion"
    assert res.metrics.bar_count == len(closes)
    assert res.metrics.trade_count >= 1
    assert all(t.side in ("BUY", "SELL") for t in res.trades)


def test_turtle_breakout_signal_entry_exit_and_empty():
    # Insufficient history -> flat.
    assert (
        generate_signal("turtle_breakout", {"entry_window": 5, "exit_window": 3}, [10.0] * 3) == 0
    )
    # Flat channel then a breakout close above the prior high -> long.
    closes = [10.0] * 10 + [12.0]
    highs = [10.5] * 10 + [12.0]
    lows = [9.5] * 10 + [11.0]
    assert (
        generate_signal(
            "turtle_breakout",
            {"entry_window": 5, "exit_window": 3},
            closes,
            highs,
            lows,
        )
        == 1
    )
    # A close below the prior exit-channel low -> flat (trailing stop).
    closes_down = [10.0] * 10 + [8.0]
    highs_down = [10.5] * 10 + [8.5]
    lows_down = [9.5] * 10 + [8.0]
    assert (
        generate_signal(
            "turtle_breakout",
            {"entry_window": 5, "exit_window": 3},
            closes_down,
            highs_down,
            lows_down,
        )
        == 0
    )


def test_turtle_breakout_runs_backtest():
    # Build a steady uptrend (clear breakout above prior highs) then a reversal (trailing-stop exit).
    closes = [10.0 + i * 1.0 for i in range(15)] + [24.0 - i * 1.5 for i in range(8)]
    res = run_backtest(
        make_bars(closes),
        strategy="turtle_breakout",
        params={"entry_window": 5, "exit_window": 3},
    )
    assert res.strategy == "turtle_breakout"
    assert res.metrics.bar_count == len(closes)
    assert res.metrics.trade_count >= 1


def test_rsi_reversion_signal_oversold_and_overbought():
    # Insufficient data -> flat.
    assert (
        generate_signal(
            "rsi_reversion", {"rsi_window": 14, "oversold": 30.0, "overbought": 70.0}, [10.0] * 5
        )
        == 0
    )
    # Monotonic decline => RSI near 0 => oversold => long.
    declining = [20.0 - i * 0.5 for i in range(30)]
    assert (
        generate_signal(
            "rsi_reversion",
            {"rsi_window": 6, "oversold": 30.0, "overbought": 70.0},
            declining,
        )
        == 1
    )
    # Monotonic rise => RSI near 100 => overbought => flat.
    rising = [10.0 + i * 0.5 for i in range(30)]
    assert (
        generate_signal(
            "rsi_reversion",
            {"rsi_window": 6, "oversold": 30.0, "overbought": 70.0},
            rising,
        )
        == 0
    )


def test_rsi_reversion_runs_backtest():
    closes = [20.0 - i * 0.5 for i in range(15)] + [13.0 + i * 0.4 for i in range(15)]
    res = run_backtest(
        make_bars(closes),
        strategy="rsi_reversion",
        params={"rsi_window": 6, "oversold": 30.0, "overbought": 70.0},
    )
    assert res.strategy == "rsi_reversion"
    assert res.metrics.bar_count == len(closes)
    assert res.metrics.trade_count >= 1


def test_new_strategies_validate_unknown_params():
    for strategy in ("bollinger_reversion", "turtle_breakout", "rsi_reversion"):
        with pytest.raises(ValueError, match="不支持参数"):
            validate_backtest_params(strategy, {"bogus": 1})
