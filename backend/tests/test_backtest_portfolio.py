"""DB-free unit tests for Phase N: ST limit detection + equal-weight portfolio backtest."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import (
    BacktestBar,
    run_portfolio_backtest,
    validate_market_rules,
)
from app.domain.market_rules import detect_st, infer_board_limits


def make_bars(prices: list[float], *, id_offset: int = 0) -> list[BacktestBar]:
    base = date(2026, 1, 1).toordinal()
    out: list[BacktestBar] = []
    for i, price in enumerate(prices):
        d = date.fromordinal(base + i)
        out.append(
            BacktestBar(
                id=i + 1 + id_offset,
                trade_date=d,
                open=price,
                high=price + 0.5,
                low=max(0.01, price - 0.5),
                close=price,
                volume=1000.0,
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return out


SYMBOL_A = [10, 10, 10, 11, 12, 13, 14, 15, 16, 17, 18]
SYMBOL_B = [10, 10, 10, 11, 12, 13, 12, 11, 10, 9, 8]
BENCHMARK = [100, 100, 101, 102, 103, 104, 103, 102, 101, 100, 99]


def test_detect_st_markers():
    assert detect_st("ST某某") is True
    assert detect_st("*ST某某") is True
    assert detect_st("S*ST前锋") is True
    assert detect_st("  *st 测试") is True
    assert detect_st("平安银行(MOCK)") is False
    assert detect_st("") is False
    assert detect_st(None) is False


def test_infer_board_limits_st_main_board_5pct():
    rule = infer_board_limits("600000", name="*ST某某")
    assert rule.is_st is True
    assert rule.board_type == "MAIN"
    assert rule.limit_up_pct == pytest.approx(5.0)
    assert rule.limit_down_pct == pytest.approx(5.0)

    normal = infer_board_limits("600000", name="浦发银行")
    assert normal.is_st is False
    assert normal.limit_up_pct == pytest.approx(10.0)

    # ChiNext/STAR/BSE keep their board limits even with an ST name.
    assert infer_board_limits("300001", name="ST创业").limit_up_pct == pytest.approx(20.0)
    assert infer_board_limits("688001", name="ST科创").limit_up_pct == pytest.approx(20.0)
    assert infer_board_limits("830001", name="ST北交").limit_up_pct == pytest.approx(30.0)


def test_validate_market_rules_applies_st_and_keeps_explicit_override():
    rules = validate_market_rules(None, code="600000", name="*ST某某")
    assert rules["is_st"] is True
    assert rules["limit_up_pct"] == pytest.approx(5.0)
    assert rules["limit_down_pct"] == pytest.approx(5.0)
    assert rules["board_type"] == "MAIN"

    # Explicit request limits always win; the other side still follows ST detection.
    explicit = validate_market_rules({"limit_up_pct": 7}, code="600000", name="*ST某某")
    assert explicit["limit_up_pct"] == pytest.approx(7.0)
    assert explicit["limit_down_pct"] == pytest.approx(5.0)

    # Explicit is_st flag works without a name.
    flagged = validate_market_rules({"is_st": True}, code="600000")
    assert flagged["is_st"] is True
    assert flagged["limit_up_pct"] == pytest.approx(5.0)


def test_portfolio_backtest_equal_weights_and_combined_curve():
    result = run_portfolio_backtest(
        {1: make_bars(SYMBOL_A), 2: make_bars(SYMBOL_B, id_offset=100)},
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
    )
    assert result.strategy == "MA_CROSS"
    assert len(result.symbols) == 2
    by_id = {s.security_id: s for s in result.symbols}
    assert by_id[1].weight_pct == pytest.approx(50.0)
    assert by_id[2].weight_pct == pytest.approx(50.0)
    assert by_id[1].allocation == pytest.approx(50000.0)
    assert by_id[2].allocation == pytest.approx(50000.0)
    # Contribution percentages sum to the total portfolio return (rounding tolerance).
    total_contrib = sum(s.contribution_pct for s in result.symbols)
    assert total_contrib == pytest.approx(result.metrics.total_return_pct, abs=0.05)
    # Combined equity curve ends at the sum of each symbol's final equity.
    assert result.equity_curve
    expected_final = sum(s.final_equity for s in result.symbols)
    assert result.equity_curve[-1]["equity"] == pytest.approx(expected_final, abs=0.02)
    assert result.metrics.trade_count >= 2
    assert result.fee_model["min_commission"] == pytest.approx(5.0)


def test_portfolio_backtest_requires_two_to_ten_securities():
    one = make_bars(SYMBOL_A)
    with pytest.raises(ValueError):
        run_portfolio_backtest(
            {1: one}, strategy="MA_CROSS", params={"fast_window": 2, "slow_window": 4}
        )
    too_many = dict.fromkeys(range(1, 12), one)
    with pytest.raises(ValueError):
        run_portfolio_backtest(
            too_many, strategy="MA_CROSS", params={"fast_window": 2, "slow_window": 4}
        )


def test_portfolio_backtest_benchmark_and_st_meta():
    result = run_portfolio_backtest(
        {1: make_bars(SYMBOL_A), 2: make_bars(SYMBOL_B, id_offset=100)},
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
        benchmark_bars=make_bars(BENCHMARK, id_offset=500),
        benchmark_security_id=99,
        meta_by_security={
            1: {"code": "600000", "name": "*ST测试", "exchange": "SH", "security_type": "stock"},
            2: {"code": "600000", "name": "正常银行", "exchange": "SH", "security_type": "stock"},
        },
    )
    by_id = {s.security_id: s for s in result.symbols}
    assert by_id[1].limit_up_pct == pytest.approx(5.0)
    assert by_id[1].board_type == "MAIN"
    assert by_id[2].limit_up_pct == pytest.approx(10.0)
    assert result.benchmark is not None
    assert result.benchmark.security_id == 99
    # Buy & hold benchmark includes fees/slippage, so it is slightly below raw price change.
    assert result.benchmark.total_return_pct < 0
    assert result.benchmark.excess_return_pct == pytest.approx(
        round(result.metrics.total_return_pct - result.benchmark.total_return_pct, 2)
    )
    assert result.rebalance_freq == "none"


def test_portfolio_monthly_rebalance_trades_and_accounting():
    prices_a = [10.0 + 0.2 * i for i in range(70)]
    prices_b = [20.0 + 0.1 * i for i in range(70)]
    result = run_portfolio_backtest(
        {1: make_bars(prices_a), 2: make_bars(prices_b, id_offset=100)},
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
        rebalance_freq="monthly",
    )
    assert result.rebalance_freq == "monthly"
    assert result.metrics.trade_count >= 2
    assert all(s.trade_count >= 1 for s in result.symbols)
    # All symbols' final equity sums to the combined final equity (no leakage).
    assert sum(s.final_equity for s in result.symbols) == pytest.approx(
        result.equity_curve[-1]["equity"], abs=0.05
    )
    assert sum(s.contribution_pct for s in result.symbols) == pytest.approx(
        result.metrics.total_return_pct, abs=0.05
    )
    # Before the first month-end signal -> execution (Feb 1 open), the portfolio is all cash.
    assert result.equity_curve[0]["date"] == "2026-01-01"
    pre_feb = [p for p in result.equity_curve if p["date"] < "2026-02-01"]
    assert pre_feb and all(p["equity"] == pytest.approx(100000.0) for p in pre_feb)
    first_feb = next(p for p in result.equity_curve if p["date"] == "2026-02-01")
    # Trades were filled at Feb 1 open; fees make equity slightly below initial cash.
    assert first_feb["equity"] < 100000.0


def test_portfolio_quarterly_rebalance_first_execution_after_quarter_end():
    prices_a = [10.0 + 0.15 * i for i in range(100)]
    prices_b = [20.0 + 0.08 * i for i in range(100)]
    result = run_portfolio_backtest(
        {1: make_bars(prices_a), 2: make_bars(prices_b, id_offset=100)},
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
        rebalance_freq="quarterly",
    )
    assert result.rebalance_freq == "quarterly"
    assert result.metrics.trade_count >= 2
    # Before Apr 1 (first execution after Q1 end) the portfolio stays all cash.
    pre_apr = [p for p in result.equity_curve if p["date"] < "2026-04-01"]
    assert pre_apr
    assert all(p["equity"] == pytest.approx(100000.0) for p in pre_apr)
    post_apr = [p for p in result.equity_curve if p["date"] >= "2026-04-01"]
    assert any(p["equity"] != pytest.approx(100000.0) for p in post_apr)


def test_portfolio_rebalance_suspension_and_invalid_frequency():
    prices_a = [10.0 + 0.2 * i for i in range(70)]
    prices_b = [20.0 + 0.1 * i for i in range(70)]
    bars_a = make_bars(prices_a)
    bars_b = make_bars(prices_b, id_offset=100)
    # Feb 1 (index 31) has zero volume -> suspension skips rebalance orders.
    idx = 31
    suspended_bar = BacktestBar(
        id=bars_a[idx].id,
        trade_date=bars_a[idx].trade_date,
        open=bars_a[idx].open,
        high=bars_a[idx].high,
        low=bars_a[idx].low,
        close=bars_a[idx].close,
        volume=0.0,
        disclosed_at=bars_a[idx].disclosed_at,
        source="mock",
    )
    bars_a[idx] = suspended_bar
    result = run_portfolio_backtest(
        {1: bars_a, 2: bars_b},
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=100000.0,
        rebalance_freq="monthly",
    )
    assert "SUSPENDED_SKIPPED" in result.metrics.blocked_by_reason
    with pytest.raises(ValueError, match="rebalance_freq"):
        run_portfolio_backtest(
            {1: bars_a, 2: bars_b},
            strategy="MA_CROSS",
            params={"fast_window": 2, "slow_window": 4},
            rebalance_freq="weekly",
        )
