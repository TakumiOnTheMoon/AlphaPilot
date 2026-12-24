"""DB-free unit tests for Phase L risk-adjusted backtest metrics & grid sorting."""

from __future__ import annotations

import math
import statistics
from datetime import UTC, date, datetime, time

import pytest

from app.domain import backtest
from app.domain.backtest import (
    BacktestBar,
    BacktestMetrics,
    BacktestResult,
    compute_calmar_ratio,
    compute_sharpe_ratio,
    run_backtest,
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


def test_sharpe_ratio_formula_and_risk_free_sensitivity():
    equity = [100.0, 102.0, 101.0, 104.0, 103.0]
    returns = [0.02, (101.0 - 102.0) / 102.0, (104.0 - 101.0) / 101.0, (103.0 - 104.0) / 104.0]
    daily_rf = 0.02 / 252
    mean_excess = sum(r - daily_rf for r in returns) / len(returns)
    expected = round((mean_excess / statistics.stdev(returns)) * math.sqrt(252), 2)
    assert compute_sharpe_ratio(equity, risk_free_rate=0.02) == expected

    higher_rf = compute_sharpe_ratio(equity, risk_free_rate=0.05)
    assert higher_rf < expected
    assert compute_sharpe_ratio([100.0, 100.0, 100.0]) == 0.0
    assert compute_sharpe_ratio([100.0]) == 0.0
    with pytest.raises(ValueError, match="不能为负"):
        compute_sharpe_ratio(equity, risk_free_rate=-0.01)


def test_calmar_ratio_formula():
    assert compute_calmar_ratio(20.0, 10.0) == 2.0
    assert compute_calmar_ratio(-10.0, 5.0) == -2.0
    assert compute_calmar_ratio(12.0, 0.0) == 0.0
    assert compute_calmar_ratio(12.0, -1.0) == 0.0


def test_run_backtest_includes_risk_metrics_and_configurable_rf():
    closes = [10, 10, 10, 10, 12, 13, 12, 11, 10, 9, 8, 9]
    res = run_backtest(
        make_bars(closes),
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        risk_free_rate=0.03,
    )
    assert res.risk_free_rate == 0.03
    assert res.metrics.risk_free_rate == 0.03
    assert res.metrics.sharpe_ratio == compute_sharpe_ratio(
        [p["equity"] for p in res.equity_curve], risk_free_rate=0.03
    )
    assert res.metrics.calmar_ratio == compute_calmar_ratio(
        res.metrics.annualized_return_pct, res.metrics.max_drawdown_pct
    )
    with pytest.raises(ValueError, match="risk_free_rate"):
        run_backtest(
            make_bars(closes),
            strategy="MA_CROSS",
            params={"fast_window": 2, "slow_window": 4},
            risk_free_rate=-0.1,
        )


def test_grid_sort_by_whitelist_and_strictly_in_sample(monkeypatch):
    def fake_run_backtest(bars, *, strategy, params, **kwargs):
        fast = int(params["fast_window"])
        # OOS deliberately rewards a different parameter than every IS metric.
        spec = {
            3: (30.0, 1.0, 1.0, -50.0),
            5: (20.0, 2.5, 2.0, 99.0),
            7: (10.0, 2.0, 3.0, 100.0),
        }[fast]
        is_ret, is_sharpe, is_calmar, oos_ret = spec
        is_metrics = BacktestMetrics(
            total_return_pct=is_ret,
            annualized_return_pct=is_ret,
            sharpe_ratio=is_sharpe,
            calmar_ratio=is_calmar,
        )
        oos_metrics = BacktestMetrics(
            total_return_pct=oos_ret,
            annualized_return_pct=oos_ret,
        )
        return BacktestResult(
            strategy=strategy,
            params=params,
            metrics=is_metrics,
            in_sample_metrics=is_metrics,
            oos_metrics=oos_metrics,
            split_config={"split_date": "2026-01-03"},
            market_rules={"board_type": "MAIN", "limit_up_pct": 10.0},
            fee_model={"commission_rate": 0.0003},
        )

    monkeypatch.setattr(backtest, "run_backtest", fake_run_backtest)
    bars = make_bars([10.0] * 5)
    kwargs = {
        "strategy": "MA_CROSS",
        "param_grid": {"fast_window": [3, 5, 7], "slow_window": [10]},
        "split_date": date(2026, 1, 3),
    }

    by_return = run_parameter_grid(bars, **kwargs)
    assert by_return.sort_by == "in_sample_total_return"
    assert [r.params["fast_window"] for r in by_return.rows] == [3, 5, 7]

    by_sharpe = run_parameter_grid(bars, sort_by="in_sample_sharpe", **kwargs)
    assert [r.params["fast_window"] for r in by_sharpe.rows] == [5, 7, 3]

    by_calmar = run_parameter_grid(bars, sort_by="in_sample_calmar", **kwargs)
    assert [r.params["fast_window"] for r in by_calmar.rows] == [7, 5, 3]

    with pytest.raises(ValueError, match="不支持的 sort_by"):
        run_parameter_grid(bars, sort_by="oos_total_return", **kwargs)
