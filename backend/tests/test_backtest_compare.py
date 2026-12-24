"""DB-free unit tests for Phase S backtest comparison (alignment, normalization, best markers)."""

from __future__ import annotations

import pytest

from app.domain.backtest_compare import CompareRunInput, build_backtest_comparison


def make_run(
    run_id: int,
    *,
    values: list[float],
    dates: list[str] | None = None,
    sharpe: float = 1.0,
    annualized: float = 10.0,
    max_dd: float = 5.0,
    trades: list[dict[str, float]] | None = None,
) -> CompareRunInput:
    days = dates or ["2026-01-01", "2026-01-02", "2026-01-03"]
    return CompareRunInput(
        run_id=run_id,
        code=f"60000{run_id}",
        name=f"标的{run_id}",
        strategy_name="MA_CROSS",
        params={"fast_window": 2, "slow_window": 5},
        start_date=days[0],
        end_date=days[-1],
        initial_cash=100000.0,
        metrics={
            "annualized_return_pct": annualized,
            "sharpe_ratio": sharpe,
            "calmar_ratio": 1.5,
            "max_drawdown_pct": max_dd,
            "win_rate_pct": 60.0,
            "risk_free_rate": 0.02,
        },
        equity_curve=[
            {"date": day, "equity": value, "cash": value * 0.1, "position": 0, "close": 10.0}
            for day, value in zip(days, values, strict=True)
        ],
        trades=trades
        or [
            {"fee": 10.0, "gross": 10000.0},
            {"fee": 5.0, "gross": 10500.0},
        ],
    )


def test_comparison_aligns_normalizes_and_marks_best():
    run_a = make_run(1, values=[100000, 105000, 110000], sharpe=1.5, annualized=12.0, max_dd=4.0)
    run_b = make_run(2, values=[100000, 98000, 102000], sharpe=0.8, annualized=6.0, max_dd=8.0)
    result = build_backtest_comparison([run_a, run_b])
    assert result["run_ids"] == [1, 2]
    assert result["aligned_dates"] == ["2026-01-01", "2026-01-02", "2026-01-03"]
    assert len(result["items"]) == 2
    item_a = result["items"][0]
    assert item_a["normalized_curve"][0]["value"] == pytest.approx(1.0)
    assert item_a["normalized_curve"][-1]["value"] == pytest.approx(1.1)
    assert item_a["metrics"]["turnover_ratio"] == pytest.approx((10000 + 10500) / 100000, abs=0.01)
    assert item_a["metrics"]["fee_drag_ratio_pct"] == pytest.approx(0.015)
    assert item_a["metrics"]["average_position_utilization_pct"] == pytest.approx(90.0)

    by_key = {row["key"]: row for row in result["metric_matrix"]}
    assert result["best_by_metric"]["sharpe_ratio"] == 1
    assert result["best_by_metric"]["annualized_return_pct"] == 1
    assert result["best_by_metric"]["max_drawdown_pct"] == 1
    assert result["best_by_metric"]["turnover_ratio"] is None
    assert by_key["sharpe_ratio"]["values"]["1"] == pytest.approx(1.5)
    assert by_key["sharpe_ratio"]["values"]["2"] == pytest.approx(0.8)
    assert by_key["sharpe_ratio"]["best_run_id"] == 1
    assert result["notice"]


def test_comparison_handles_partial_overlap_and_validation():
    run_a = make_run(
        1, values=[100000, 105000, 110000], dates=["2026-01-01", "2026-01-02", "2026-01-03"]
    )
    run_b = make_run(
        2, values=[200000, 210000, 220000], dates=["2026-01-02", "2026-01-03", "2026-01-04"]
    )
    result = build_backtest_comparison([run_a, run_b])
    assert result["aligned_dates"] == ["2026-01-02", "2026-01-03"]
    assert result["items"][0]["normalized_curve"][0]["value"] == pytest.approx(1.0)
    assert result["items"][0]["normalized_curve"][-1]["value"] == pytest.approx(
        110000 / 105000, abs=0.001
    )
    assert result["items"][1]["normalized_curve"][-1]["value"] == pytest.approx(
        210000 / 200000, abs=0.001
    )

    with pytest.raises(ValueError):
        build_backtest_comparison([run_a])
    with pytest.raises(ValueError):
        build_backtest_comparison([run_a, run_a])
    with pytest.raises(ValueError):
        build_backtest_comparison([make_run(i, values=[1, 2, 3]) for i in range(1, 6)])
