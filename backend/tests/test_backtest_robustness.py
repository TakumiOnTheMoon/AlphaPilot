"""DB-free unit tests for Phase S: Walk-Forward + Monte Carlo robustness."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import BacktestBar
from app.domain.backtest_robustness import (
    DEFAULT_MONTE_CARLO_PATHS,
    DEFAULT_MONTE_CARLO_SEED,
    run_monte_carlo,
    run_walk_forward,
)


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


def wave_prices(n: int = 120) -> list[float]:
    prices: list[float] = []
    price = 10.0
    for i in range(n):
        price += 0.18 if (i // 12) % 2 == 0 else -0.14
        prices.append(round(max(1.0, price), 4))
    return prices


def test_walk_forward_windows_no_lookahead_and_stitched_curve():
    bars = make_bars(wave_prices(120))
    result = run_walk_forward(
        bars,
        strategy="MA_CROSS",
        param_grid={"fast_window": [2, 3], "slow_window": [6, 9]},
        train_days=30,
        test_days=10,
        step_days=10,
    )
    assert result.window_count == len(result.windows)
    assert result.window_count >= 3
    for w in result.windows:
        assert w.train_end < w.test_start
        assert w.train_start <= w.train_end
        assert w.test_start <= w.test_end
        assert 2 <= w.best_params["fast_window"] < w.best_params["slow_window"]
        assert w.in_sample_metrics.bar_count > 0
        assert w.oos_metrics.bar_count > 0
    dates = [p["date"] for p in result.oos_equity_curve]
    assert dates == sorted(dates)
    assert len(set(dates)) == len(dates)
    assert result.oos_equity_curve[0]["equity"] == pytest.approx(100000.0)
    assert result.oos_metrics["bar_count"] == len(result.oos_equity_curve)
    assert result.avg_degradation_pct == pytest.approx(
        round(result.avg_is_return_pct - result.avg_oos_return_pct, 2)
    )
    assert result.notice


def test_walk_forward_is_deterministic_and_validates_inputs():
    bars = make_bars(wave_prices(120))
    kwargs = {
        "strategy": "MOMENTUM",
        "param_grid": {"lookback_window": [4, 8], "threshold_pct": [0.5, 2.0]},
        "train_days": 30,
        "test_days": 10,
        "step_days": 20,
    }
    first = run_walk_forward(bars, **kwargs)
    second = run_walk_forward(bars, **kwargs)
    assert asdict(first) == asdict(second)

    with pytest.raises(ValueError):
        run_walk_forward(make_bars([10.0] * 10), strategy="MA_CROSS", train_days=20, test_days=10)
    with pytest.raises(ValueError):
        run_walk_forward(bars, strategy="MA_CROSS", train_days=0)
    with pytest.raises(ValueError):
        run_walk_forward(bars, strategy="MA_CROSS", sort_by="oos_return")


def test_monte_carlo_deterministic_fan_and_tail_metrics():
    returns = [1.2, -0.8, 0.5, -1.5, 0.9, 0.3, -0.4, 1.8, -0.2, 0.6]
    first = run_monte_carlo(returns, n_paths=120, seed=42, horizon=30)
    second = run_monte_carlo(returns, n_paths=120, seed=42, horizon=30)
    assert asdict(first) == asdict(second)
    assert first.n_paths == 120
    assert first.seed == DEFAULT_MONTE_CARLO_SEED
    assert first.sample_size == len(returns)
    assert first.horizon == 30
    assert len(first.fan_curve) == 31
    for point in first.fan_curve:
        assert point.p5 <= point.p25 <= point.p50 <= point.p75 <= point.p95
    assert first.fan_curve[0].p5 == pytest.approx(100000.0)
    assert set(first.terminal_percentiles) == {"p5", "p25", "p50", "p75", "p95"}
    assert first.extreme_max_drawdown_pct >= 0.0
    assert 0.0 <= first.tail_survival_probability <= 1.0
    assert first.loss_probability == pytest.approx(1.0 - first.tail_survival_probability, abs=1e-4)
    other = run_monte_carlo(returns, n_paths=120, seed=7, horizon=30)
    assert asdict(first) != asdict(other)


def test_monte_carlo_all_positive_and_all_negative_bounds():
    up = run_monte_carlo([1.0] * 20, n_paths=DEFAULT_MONTE_CARLO_PATHS, horizon=20)
    assert up.tail_survival_probability == 1.0
    assert up.extreme_max_drawdown_pct == 0.0
    down = run_monte_carlo([-2.0] * 20, n_paths=50, horizon=20)
    assert down.tail_survival_probability == 0.0
    assert down.extreme_max_drawdown_pct > 0.0


def test_monte_carlo_empty_returns_and_bad_params():
    empty = run_monte_carlo([], n_paths=10, horizon=5)
    assert empty.n_paths == 0
    assert empty.fan_curve == []
    with pytest.raises(ValueError):
        run_monte_carlo([1.0], n_paths=1)
    with pytest.raises(ValueError):
        run_monte_carlo([1.0], n_paths=10, horizon=0)
    with pytest.raises(ValueError):
        run_monte_carlo([1.0], initial_equity=0)
