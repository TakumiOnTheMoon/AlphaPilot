"""DB-free unit tests for Phase R-2 backtest analytics (distribution, rolling, drawdowns)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.backtest_analytics import (
    build_backtest_analytics,
    compute_return_distribution,
    compute_rolling_metrics,
    compute_top_drawdowns,
    equity_returns_pct,
)


def curve(values: list[float]) -> list[dict[str, object]]:
    start = date(2026, 1, 1)
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "equity": value}
        for i, value in enumerate(values)
    ]


def test_equity_returns_pct_and_empty_safety():
    assert equity_returns_pct([]) == []
    assert equity_returns_pct(curve([100.0])) == []
    returns = equity_returns_pct(curve([100.0, 110.0, 99.0]))
    assert returns == pytest.approx([10.0, -10.0])


def test_return_distribution_stats_histogram_and_var():
    dist = compute_return_distribution(curve([100.0, 110.0, 99.0, 108.9]), bins=3)
    assert dist.sample_size == 3
    assert sum(bucket.count for bucket in dist.histogram) == 3
    assert len(dist.histogram) == 3
    assert dist.mean_pct == pytest.approx((10.0 - 10.0 + 10.0) / 3, abs=0.01)
    assert dist.median_pct == pytest.approx(10.0)
    assert dist.var_95_pct == pytest.approx(-8.0, abs=0.01)
    assert dist.std_pct > 0
    assert dist.skewness == pytest.approx(-1.7321, abs=0.01)

    empty = compute_return_distribution([])
    assert empty.sample_size == 0
    assert empty.histogram == []
    flat = compute_return_distribution(curve([100.0, 100.0, 100.0]))
    assert flat.sample_size == 2
    assert len(flat.histogram) == 1
    assert flat.histogram[0].count == 2


def test_rolling_metrics_empty_when_insufficient_and_populated_at_61_points():
    assert compute_rolling_metrics(curve([100.0 + i for i in range(60)]), window=60) == []
    values = [100.0 * (1.002**i) for i in range(61)]
    rolling = compute_rolling_metrics(curve(values), window=60, risk_free_rate=0.02)
    assert len(rolling) == 1
    point = rolling[0]
    assert point.date == "2026-03-02"
    assert point.annualized_volatility_pct == pytest.approx(0.0, abs=1e-6)
    assert point.sharpe == pytest.approx(0.0, abs=1e-6)
    with pytest.raises(ValueError):
        compute_rolling_metrics(curve(values), window=1)
    with pytest.raises(ValueError):
        compute_rolling_metrics(curve(values), window=60, risk_free_rate=-0.1)


def test_top_drawdowns_sorted_with_recovery_and_unrecovered():
    values = [100.0, 120.0, 90.0, 100.0, 120.0, 130.0, 117.0, 130.0, 110.0, 115.0]
    episodes = compute_top_drawdowns(curve(values), top_n=3)
    assert len(episodes) == 3
    depths = [ep.depth_pct for ep in episodes]
    assert depths == sorted(depths, reverse=True)
    assert episodes[0].depth_pct == pytest.approx(25.0)
    assert episodes[0].start_date == "2026-01-02"
    assert episodes[0].trough_date == "2026-01-03"
    assert episodes[0].recovery_date == "2026-01-05"
    assert episodes[0].recovery_days == 2
    assert episodes[0].recovered is True
    # Unrecovered deepest remaining episode (130 -> 110 = 15.38%).
    unrecovered = next(ep for ep in episodes if not ep.recovered)
    assert unrecovered.depth_pct == pytest.approx(15.38, abs=0.01)
    assert unrecovered.recovery_date is None
    assert unrecovered.recovery_days >= 0

    assert compute_top_drawdowns([]) == []
    assert compute_top_drawdowns(curve([100.0, 101.0, 102.0])) == []


def test_capital_efficiency_utilization_and_fee_drag():
    points = [
        {"date": "2026-01-01", "equity": 100000.0, "cash": 100000.0, "position": 0, "close": 10.0},
        {"date": "2026-01-02", "equity": 105000.0, "cash": 0.0, "position": 10000, "close": 10.5},
        {
            "date": "2026-01-03",
            "equity": 110000.0,
            "cash": 55000.0,
            "position": 5000,
            "close": 11.0,
        },
    ]
    trades = [
        {"fee": 10.0, "gross": 100000.0},
        {"fee": 5.0, "gross": 52500.0},
    ]
    analytics = build_backtest_analytics(points, risk_free_rate=0.02, trades=trades)
    # invested ratios: 0%, 100%, 50% -> avg 50%, idle 50%
    assert analytics.average_position_utilization_pct == pytest.approx(50.0)
    assert analytics.idle_cash_ratio_pct == pytest.approx(50.0)
    assert analytics.total_fees == pytest.approx(15.0)
    assert analytics.fee_drag_ratio_pct == pytest.approx(0.015)
    assert analytics.fee_drag_ratio_of_gain_pct == pytest.approx(15.0 / 10000.0 * 100.0, abs=0.01)
    assert analytics.annualized_volatility_pct > 0

    no_cash = build_backtest_analytics(curve([100.0, 101.0]))
    assert no_cash.average_position_utilization_pct is None
    assert no_cash.idle_cash_ratio_pct is None
    assert no_cash.total_fees == 0.0
    assert no_cash.fee_drag_ratio_of_gain_pct == 0.0


def test_build_backtest_analytics_combines_sections():
    values = [100.0 + (i % 7) * 0.5 for i in range(70)]
    analytics = build_backtest_analytics(
        curve(values), rolling_window=60, risk_free_rate=0.02, bins=5, top_n=3
    )
    assert analytics.rolling_window == 60
    assert analytics.return_distribution.sample_size == 69
    assert len(analytics.return_distribution.histogram) == 5
    assert len(analytics.rolling) == 10
    assert len(analytics.top_drawdowns) <= 3
