"""A08: shared equity metrics and drawdown period extraction."""

from __future__ import annotations

from app.domain.equity_metrics import compute_equity_metrics, extract_drawdown_periods


def test_compute_equity_metrics_flat_and_monotonic():
    flat = compute_equity_metrics([100.0] * 10, initial_cash=100.0)
    assert flat["total_return_pct"] == 0.0
    assert flat["max_drawdown_pct"] == 0.0
    assert flat["sharpe_ratio"] == 0.0
    assert flat["bar_count"] == 10

    up = compute_equity_metrics([100.0, 110.0, 121.0], initial_cash=100.0)
    assert up["total_return_pct"] == 21.0
    assert up["max_drawdown_pct"] == 0.0
    assert up["final_equity"] == 121.0

    empty = compute_equity_metrics([], initial_cash=50000.0)
    assert empty["bar_count"] == 0 and empty["final_equity"] == 50000.0


def test_extract_drawdown_periods_multiple_and_recovering():
    dates = [
        "2026-01-01",
        "2026-01-02",
        "2026-01-03",
        "2026-01-04",
        "2026-01-05",
        "2026-01-06",
        "2026-01-07",
    ]
    curve = [100.0, 90.0, 100.0, 80.0, 100.0, 60.0, 55.0]
    periods = extract_drawdown_periods(dates, curve, top_n=3)
    assert len(periods) == 3
    assert [p["depth_pct"] for p in periods] == sorted(
        [p["depth_pct"] for p in periods], reverse=True
    )
    assert periods[0]["start_date"] == "2026-01-05"
    assert periods[0]["trough_date"] == "2026-01-07"
    assert periods[0]["status"] == "recovering"
    assert periods[0]["recovery_date"] is None
    assert periods[0]["duration_days"] == 2
    assert any(p["status"] == "recovered" and p["recovery_date"] for p in periods)

    single = extract_drawdown_periods(["2026-01-01"], [100.0])
    assert single == []
