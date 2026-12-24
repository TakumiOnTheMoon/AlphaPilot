"""Phase U Stage 4: DB-free tests for strategy combination and parameter heatmap."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.domain.backtest import BacktestBar, run_backtest
from app.domain.portfolio_strategy_backtest import (
    MAX_HEATMAP_AXIS,
    CombineRunInput,
    build_parameter_heatmap,
    combine_strategy_runs,
)


def _bars(n: int = 90) -> list[BacktestBar]:
    out: list[BacktestBar] = []
    base = date(2025, 1, 2)
    price = 10.0
    for idx in range(n):
        day = base.fromordinal(base.toordinal() + idx)
        drift = 0.012 if idx % 30 < 18 else -0.009
        price = max(2.0, price * (1 + drift))
        out.append(
            BacktestBar(
                id=idx + 1,
                trade_date=day,
                open=round(price * 0.995, 2),
                high=round(price * 1.01, 2),
                low=round(price * 0.99, 2),
                close=round(price, 2),
                volume=10000.0 + idx * 10,
                business_time=day,
                disclosed_at=datetime(day.year, day.month, day.day, 9, 0, tzinfo=UTC),
                source="mock",
            )
        )
    return out


def _run_input(
    run_id: int, curve: list[dict], *, weight: float, code: str = "600000"
) -> CombineRunInput:
    return CombineRunInput(
        run_id=run_id,
        code=code,
        name="测试标的",
        strategy_name="MA_CROSS",
        params={"fast_window": 5, "slow_window": 20},
        start_date=curve[0]["date"],
        end_date=curve[-1]["date"],
        initial_cash=100000.0,
        metrics={},
        equity_curve=curve,
        weight=weight,
    )


def test_combine_strategy_runs_aligns_weighs_and_correlates():
    days = ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"]
    curve_a = [
        {"date": days[0], "equity": 100000.0},
        {"date": days[1], "equity": 110000.0},
        {"date": days[2], "equity": 105000.0},
        {"date": days[3], "equity": 120000.0},
    ]
    curve_b = [
        {"date": "2026-01-01", "equity": 50000.0},
        {"date": days[0], "equity": 100000.0},
        {"date": days[1], "equity": 105000.0},
        {"date": days[2], "equity": 100000.0},
        {"date": days[3], "equity": 110000.0},
    ]
    result = combine_strategy_runs(
        [_run_input(1, curve_a, weight=1.0), _run_input(2, curve_b, weight=3.0, code="000001")]
    )
    assert result.aligned_dates == days
    assert result.weights == {"1": 0.25, "2": 0.75}
    assert result.date_range == {"start": days[0], "end": days[-1], "points": 4}
    assert result.equity_curve[1]["equity"] == pytest.approx(106250.0)
    assert result.metrics["final_equity"] == pytest.approx(112500.0)
    assert result.metrics["bar_count"] == 4
    assert result.metrics["total_return_pct"] == pytest.approx(12.5)
    assert result.metrics["sharpe_ratio"] is not None
    assert result.metrics["annualized_volatility_pct"] >= 0
    assert [c["weight_pct"] for c in result.components] == [25.0, 75.0]
    corr = result.correlation
    assert corr["run_ids"] == [1, 2]
    assert corr["matrix"][0][0] == 1.0 and corr["matrix"][1][1] == 1.0
    assert corr["matrix"][0][1] is not None and -1.0 <= corr["matrix"][0][1] <= 1.0
    assert "不构成投资建议" in result.notice


def test_combine_rejects_bad_inputs():
    days = ["2026-01-02", "2026-01-05"]
    curve = [{"date": d, "equity": 100000.0} for d in days]
    with pytest.raises(ValueError):
        combine_strategy_runs([_run_input(1, curve, weight=1.0)])
    with pytest.raises(ValueError):
        combine_strategy_runs([_run_input(1, curve, weight=1.0), _run_input(1, curve, weight=1.0)])
    with pytest.raises(ValueError):
        combine_strategy_runs([_run_input(1, curve, weight=1.0), _run_input(2, curve, weight=0.0)])
    disjoint = [
        {"date": "2026-02-01", "equity": 100000.0},
        {"date": "2026-02-02", "equity": 100100.0},
    ]
    with pytest.raises(ValueError):
        combine_strategy_runs(
            [_run_input(1, curve, weight=1.0), _run_input(2, disjoint, weight=1.0)]
        )


def test_parameter_heatmap_grid_metric_and_plateau():
    bars = _bars()
    result = build_parameter_heatmap(
        bars,
        strategy="MA_CROSS",
        x_param="fast_window",
        x_values=[3, 5, 8],
        y_param="slow_window",
        y_values=[10, 20, 30],
        metric="sharpe",
    )
    assert result["x_values"] == [3, 5, 8]
    assert result["y_values"] == [10, 20, 30]
    assert result["evaluated_count"] == 9 and result["skipped_invalid"] == 0
    assert len(result["cells"]) == 9
    assert result["metric_key"] == "sharpe_ratio"
    assert result["higher_is_better"] is True
    assert result["best_cell"]["params"]["fast_window"] in {3, 5, 8}
    plateau = result["plateau_analysis"]
    assert plateau["quality"] in {"plateau", "isolated_peak"}
    assert plateau["neighbor_count"] >= 0
    for cell in result["cells"]:
        assert cell["valid"] is True
        assert cell["sharpe_ratio"] is not None
        assert cell["annualized_return_pct"] is not None
        assert cell["max_drawdown_pct"] is not None
    md = build_parameter_heatmap(
        bars,
        strategy="MA_CROSS",
        x_param="fast_window",
        x_values=[3, 5],
        y_param="slow_window",
        y_values=[10, 20],
        metric="max_drawdown",
    )
    assert md["metric_key"] == "max_drawdown_pct"
    assert md["higher_is_better"] is False


def test_parameter_heatmap_validates_limits_and_invalid_cells():
    bars = _bars()
    with pytest.raises(ValueError):
        build_parameter_heatmap(
            bars,
            strategy="MA_CROSS",
            x_param="fast_window",
            x_values=[3],
            y_param="slow_window",
            y_values=[10, 20],
        )
    with pytest.raises(ValueError):
        build_parameter_heatmap(
            bars,
            strategy="MA_CROSS",
            x_param="fast_window",
            x_values=list(range(2, 2 + MAX_HEATMAP_AXIS + 1)),
            y_param="slow_window",
            y_values=[10, 20],
        )
    with pytest.raises(ValueError):
        build_parameter_heatmap(
            bars,
            strategy="MA_CROSS",
            x_param="fast_window",
            x_values=[3, 5],
            y_param="fast_window",
            y_values=[3, 5],
        )
    mixed = build_parameter_heatmap(
        bars,
        strategy="MA_CROSS",
        x_param="fast_window",
        x_values=[5, 15],
        y_param="slow_window",
        y_values=[10, 20],
    )
    assert mixed["evaluated_count"] == 3 and mixed["skipped_invalid"] == 1
    invalid = [c for c in mixed["cells"] if not c["valid"]]
    assert invalid and invalid[0]["sharpe_ratio"] is None and invalid[0]["error"]


def test_backtest_engine_metrics_align_with_heatmap():
    bars = _bars()
    result = run_backtest(
        bars,
        strategy="MA_CROSS",
        params={"fast_window": 5, "slow_window": 20},
        start=bars[0].trade_date,
        end=bars[-1].trade_date,
    )
    assert result.metrics.trade_count >= 1
    assert result.equity_curve
