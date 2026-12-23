"""DB-free unit tests for deterministic parameter grid search (Phase J)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain import backtest
from app.domain.backtest import (
    BacktestBar,
    BacktestMetrics,
    BacktestResult,
    run_parameter_grid,
)


def make_bars(closes: list[float]) -> list[BacktestBar]:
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
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return bars


def test_grid_requires_split_and_respects_cap():
    bars = make_bars([10 + i * 0.1 for i in range(40)])
    with pytest.raises(ValueError, match="必须传入 split_date"):
        run_parameter_grid(bars, strategy="MA_CROSS")

    big = {"fast_window": [2, 3, 4, 5, 6, 7], "slow_window": [10, 11, 12, 13, 14]}
    with pytest.raises(ValueError, match="超过上限"):
        run_parameter_grid(bars, strategy="MA_CROSS", param_grid=big, split_date=date(2026, 1, 20))

    with pytest.raises(ValueError, match="不支持网格参数"):
        run_parameter_grid(
            bars,
            strategy="MA_CROSS",
            param_grid={"code": [1]},
            split_date=date(2026, 1, 20),
        )
    with pytest.raises(ValueError, match="非空列表"):
        run_parameter_grid(
            bars,
            strategy="MA_CROSS",
            param_grid={"fast_window": []},
            split_date=date(2026, 1, 20),
        )
    with pytest.raises(ValueError, match="不能同时指定"):
        run_parameter_grid(
            bars,
            strategy="MA_CROSS",
            split_date=date(2026, 1, 20),
            in_sample_ratio=0.5,
        )


def test_grid_filters_invalid_combinations():
    bars = make_bars([10 + i * 0.1 for i in range(40)])
    grid = {"fast_window": [5, 20], "slow_window": [10, 15]}
    res = run_parameter_grid(
        bars, strategy="MA_CROSS", param_grid=grid, split_date=date(2026, 1, 20)
    )
    assert res.total_combinations == 4
    assert res.evaluated == 2  # fast=20 >= slow=10/15 filtered out
    assert res.skipped_invalid == 2
    assert all(r.params["fast_window"] == 5 for r in res.rows)
    assert res.sort_by == "in_sample_total_return_pct"
    assert res.max_combinations == 25


def test_grid_ranks_by_in_sample_never_oos(monkeypatch):
    calls: list[dict] = []

    def fake_run_backtest(bars, *, strategy, params, **kwargs):
        calls.append(dict(params))
        fast = int(params["fast_window"])
        if fast == 3:
            is_ret, oos_ret = 25.0, -5.0  # best IS, worst OOS
        else:
            is_ret, oos_ret = 5.0, 30.0  # worse IS, best OOS
        is_metrics = BacktestMetrics(total_return_pct=is_ret, annualized_return_pct=is_ret)
        oos_metrics = BacktestMetrics(total_return_pct=oos_ret, annualized_return_pct=oos_ret)
        return BacktestResult(
            strategy=strategy,
            params=params,
            metrics=BacktestMetrics(total_return_pct=is_ret + oos_ret),
            in_sample_metrics=is_metrics,
            oos_metrics=oos_metrics,
            split_config={"split_date": "2026-01-20"},
            market_rules={"board_type": "MAIN", "limit_up_pct": 10.0},
            fee_model={"commission_rate": 0.0003},
        )

    monkeypatch.setattr(backtest, "run_backtest", fake_run_backtest)
    bars = make_bars([10.0] * 5)
    res = run_parameter_grid(
        bars,
        strategy="MA_CROSS",
        param_grid={"fast_window": [3, 5], "slow_window": [10]},
        split_date=date(2026, 1, 20),
    )
    assert [r.params["fast_window"] for r in res.rows] == [3, 5]  # IS winner first
    assert res.rows[0].rank == 1
    assert res.rows[0].in_sample_metrics.total_return_pct == 25.0
    assert res.rows[0].oos_metrics.total_return_pct == -5.0
    assert res.rows[0].oos_degradation == 30.0  # IS 25 - OOS (-5)
    assert res.rows[1].oos_degradation == -25.0  # IS 5 - OOS 30
    assert len(calls) == 2
    assert res.rows[0].result is None  # collect_results defaults to False


def test_grid_collect_results_and_default_grid():
    bars = make_bars([10 + (0.3 if i % 4 else -0.2) * i for i in range(40)])
    res = run_parameter_grid(
        bars,
        strategy="MOMENTUM",
        split_date=date(2026, 1, 20),
        collect_results=True,
    )
    assert res.total_combinations == 9  # default MOMENTUM grid 3x3
    assert res.evaluated == 9
    assert res.skipped_invalid == 0
    assert all(r.result is not None for r in res.rows)
    returns = [r.in_sample_metrics.total_return_pct for r in res.rows]
    assert returns == sorted(returns, reverse=True)
    for row in res.rows:
        assert row.oos_degradation == round(
            row.in_sample_metrics.total_return_pct - row.oos_metrics.total_return_pct, 2
        )
        assert row.oos_metrics.bar_count > 0
        assert row.in_sample_metrics.bar_count > 0
