"""F01: stateful_event backtest domain tests (all 5 strategies + stats consistency)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from app.domain.backtest import STRATEGY_SCHEMAS, BacktestBar, run_backtest
from app.domain.backtest_stateful import (
    EXECUTION_MODEL_STATEFUL,
    STATEFUL_REASONS,
    STATEFUL_SUPPORTED,
    compute_execution_stats,
    run_stateful_backtest,
)


def _bars(closes: list[float]) -> list[BacktestBar]:
    start = date(2026, 1, 1)
    out: list[BacktestBar] = []
    for i, close in enumerate(closes):
        d = date.fromordinal(start.toordinal() + i)
        out.append(
            BacktestBar(
                id=i + 1,
                trade_date=d,
                open=close,
                high=close * 1.005,
                low=close * 0.995,
                close=close,
                volume=1000,
                quality_status="ok",
                is_conflict=False,
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return out


def _oscillating(n: int = 120, base: float = 20.0) -> list[float]:
    return [base + 4.0 * (i % 15) / 15.0 - 2.0 * ((i // 15) % 2) for i in range(n)]


def test_all_five_strategies_supported_with_reason_codes():
    assert set(STATEFUL_SUPPORTED) == set(STRATEGY_SCHEMAS)
    closes = _oscillating()
    for strategy, (entry_reason, exit_reason) in STATEFUL_REASONS.items():
        result = run_stateful_backtest(_bars(closes), strategy=strategy)
        assert result.execution_model == EXECUTION_MODEL_STATEFUL
        assert "fill_count" in (result.execution_stats.__dict__ if result.execution_stats else {})
        assert result.simulated_fills or result.metrics.trade_count == 0
        for fill in result.simulated_fills:
            assert fill.reason in (entry_reason, exit_reason)
        # Stats consistency: fills count == trades count, round_trips == SELL fills.
        stats = compute_execution_stats(result.trades)
        assert stats.fill_count == len(result.trades)
        assert stats.round_trips == sum(1 for t in result.trades if t.side == "SELL")
        assert result.execution_stats is not None
        assert result.execution_stats.round_trips == stats.round_trips


def test_ma_cross_golden_death_reasons():
    # Uptrend then downtrend -> golden cross entry then death cross exit.
    closes = (
        [10.0] * 20
        + [10.0 + 0.4 * i for i in range(1, 25)]
        + [18.4 - 0.5 * i for i in range(1, 30)]
    )
    res = run_stateful_backtest(
        _bars(closes), strategy="MA_CROSS", params={"fast_window": 3, "slow_window": 8}
    )
    reasons = [f.reason for f in res.simulated_fills]
    assert "ma_golden_cross_entry" in reasons
    assert "ma_death_cross_exit" in reasons


def test_momentum_entry_exit_reasons():
    closes = (
        [10.0] * 12
        + [10.0 + 0.4 * i for i in range(1, 20)]
        + [17.6 - 0.5 * i for i in range(1, 25)]
    )
    res = run_stateful_backtest(
        _bars(closes), strategy="MOMENTUM", params={"lookback_window": 5, "threshold_pct": 2.0}
    )
    reasons = [f.reason for f in res.simulated_fills]
    assert "momentum_entry" in reasons
    assert "momentum_exit" in reasons


def test_bollinger_lower_entry_mean_exit_reasons():
    closes = [20.0] * 25 + [15.0, 14.0, 13.0, 14.0, 16.0, 18.0, 20.0, 21.0]
    res = run_stateful_backtest(
        _bars(closes), strategy="bollinger_reversion", params={"window": 10, "num_std": 1.0}
    )
    reasons = [f.reason for f in res.simulated_fills]
    assert "bb_lower_entry" in reasons
    assert "bb_mean_exit" in reasons


def test_stateful_differs_from_stateless_for_all_strategies():
    closes = _oscillating()
    for strategy in STATEFUL_SUPPORTED:
        sf = run_stateful_backtest(_bars(closes), strategy=strategy)
        st = run_backtest(_bars(closes), strategy=strategy)
        assert sf.execution_model == EXECUTION_MODEL_STATEFUL
        assert st.execution_model == "stateless_target_weight"
        assert sf.metrics.bar_count == st.metrics.bar_count
