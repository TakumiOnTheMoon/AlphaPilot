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
