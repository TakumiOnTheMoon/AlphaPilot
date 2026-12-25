"""DB-free unit tests for deterministic strategy & backtest engine (Phase G)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import (
    STRATEGY_SCHEMAS,
    BacktestBar,
    generate_signal,
    run_backtest,
    validate_backtest_params,
)


def make_bars(
    closes: list[float],
    *,
    quality: str = "ok",
    disclosed_hour: int = 9,
    conflict: bool = False,
) -> list[BacktestBar]:
    start = date(2026, 1, 1)
    bars = []
    for idx, close in enumerate(closes):
        d = date.fromordinal(start.toordinal() + idx)
        bars.append(
            BacktestBar(
                id=idx + 1,
                trade_date=d,
                open=close,
                high=close + 1,
                low=close - 1,
                close=close,
                volume=1000,
                quality_status=quality,
                is_conflict=conflict,
                disclosed_at=datetime.combine(d, time(disclosed_hour, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return bars


def test_strategy_whitelist_and_params():
    assert set(STRATEGY_SCHEMAS) == {
        "MA_CROSS",
        "MOMENTUM",
        "bollinger_reversion",
        "turtle_breakout",
        "rsi_reversion",
    }
    assert validate_backtest_params("MA_CROSS", {"fast_window": 3, "slow_window": 5}) == {
        "fast_window": 3,
        "slow_window": 5,
    }
    assert validate_backtest_params("MOMENTUM", {}) == {"lookback_window": 10, "threshold_pct": 2.0}
    assert validate_backtest_params("bollinger_reversion", {}) == {"window": 20, "num_std": 2.0}
    assert validate_backtest_params("turtle_breakout", {}) == {
        "entry_window": 20,
        "exit_window": 10,
    }
    assert validate_backtest_params("rsi_reversion", {}) == {
        "rsi_window": 14,
        "oversold": 30.0,
        "overbought": 70.0,
    }
    with pytest.raises(ValueError, match="不支持参数|不支持的策略"):
        validate_backtest_params("MA_CROSS", {"code": "eval('1')"})
    with pytest.raises(ValueError, match="fast_window 必须小于"):
        validate_backtest_params("MA_CROSS", {"fast_window": 10, "slow_window": 5})
    with pytest.raises(ValueError, match="exit_window 必须小于"):
        validate_backtest_params("turtle_breakout", {"entry_window": 10, "exit_window": 20})
    with pytest.raises(ValueError, match="oversold 必须小于"):
        validate_backtest_params("rsi_reversion", {"oversold": 50, "overbought": 50})
    with pytest.raises(ValueError, match="不支持的策略"):
        validate_backtest_params("CUSTOM_EVAL", {})


def test_ma_cross_and_momentum_signals():
    closes = [10, 10, 10, 10, 12, 14, 16, 14, 11, 9]
    assert generate_signal("MA_CROSS", {"fast_window": 2, "slow_window": 4}, closes[:3]) == 0
    assert generate_signal("MA_CROSS", {"fast_window": 2, "slow_window": 4}, closes[:7]) == 1
    assert generate_signal("MA_CROSS", {"fast_window": 2, "slow_window": 4}, closes) == 0
    assert (
        generate_signal("MOMENTUM", {"lookback_window": 3, "threshold_pct": 5.0}, closes[:7]) == 1
    )
    assert (
        generate_signal("MOMENTUM", {"lookback_window": 3, "threshold_pct": 5.0}, closes[:4]) == 0
    )


def test_t_plus_one_fill_fee_slippage_and_metrics():
    closes = [10, 10, 10, 10, 12, 13, 12, 11, 10, 9, 8]
    res = run_backtest(
        make_bars(closes),
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
        fee_rate=0.001,
        slippage_bps=10.0,
    )
    assert res.trades
    first = res.trades[0]
    assert first.side == "BUY" and first.fill_date > first.signal_date  # T signal -> T+1 fill
    assert first.fill_price == pytest.approx(first.gross / first.quantity)
    assert first.fee == pytest.approx(
        first.commission + first.stamp_tax + first.transfer_fee, abs=0.01
    )
    assert first.commission == pytest.approx(max(first.gross * 0.001, 5.0), abs=0.01)
    assert first.stamp_tax == 0.0  # buy side has no stamp tax
    assert first.transfer_fee > 0
    assert first.slippage_cost > 0
    assert first.quantity % 100 == 0
    assert res.metrics.trade_count == len(res.trades)
    assert res.metrics.max_drawdown_pct >= 0
    assert res.metrics.bar_count == len(closes)
    assert res.metrics.skipped_quality_bars == 0
    assert len(res.equity_curve) == len(closes)
    assert res.metrics.final_cash == res.equity_curve[-1]["equity"]
    assert res.notice.startswith("历史模拟")


def test_quality_bars_and_undisclosed_bars_skipped():
    bars = make_bars([10, 11, 12, 13], quality="suspicious")
    res = run_backtest(bars, strategy="MOMENTUM", params={"lookback_window": 2, "threshold_pct": 1})
    assert res.metrics.bar_count == 0
    assert res.metrics.skipped_quality_bars == 4
    assert res.trades == []

    conflict = make_bars([10, 11, 12, 13], conflict=True)
    res2 = run_backtest(conflict, strategy="MOMENTUM")
    assert res2.metrics.skipped_quality_bars == 4

    # disclosed_at after the conservative signal as_of (09:00 UTC) -> excluded.
    late = make_bars([10, 11, 12, 13], disclosed_hour=10)
    res3 = run_backtest(late, strategy="MOMENTUM")
    assert res3.metrics.bar_count == 0 and res3.metrics.skipped_quality_bars == 4


def test_no_look_ahead_bias_when_future_bars_change():
    base = [10, 10, 10, 10, 11, 12, 13, 12, 11, 10, 9, 8]
    future_mutated = list(base)
    future_mutated[8:] = [999.0] * (len(base) - 8)  # mutate only bars from index 8 onward
    params = {"fast_window": 2, "slow_window": 4}
    before = run_backtest(make_bars(base), strategy="MA_CROSS", params=params)
    after = run_backtest(make_bars(future_mutated), strategy="MA_CROSS", params=params)
    # All trades filling before the mutated window must be identical.
    early_before = [t for t in before.trades if t.fill_date <= date(2026, 1, 8)]
    early_after = [t for t in after.trades if t.fill_date <= date(2026, 1, 8)]
    assert early_before == early_after
    assert before.equity_curve[:7] == after.equity_curve[:7]
