"""A20: pure-Python Monte Carlo simulation and CVaR engine."""

from __future__ import annotations

import pytest

from app.domain.monte_carlo import run_portfolio_monte_carlo


def test_monte_carlo_reproducibility_quantiles_and_tail_metrics():
    hist = [0.01, -0.02, 0.015, -0.03, 0.008, -0.005, 0.012, -0.018]
    first = run_portfolio_monte_carlo(hist, horizon_days=30, num_paths=200, seed=42)
    second = run_portfolio_monte_carlo(hist, horizon_days=30, num_paths=200, seed=42)
    assert first == second
    assert len(first["p50_curve"]) == 31
    for t in range(31):
        assert (
            first["p10_curve"][t]
            <= first["p25_curve"][t]
            <= first["p50_curve"][t]
            <= first["p75_curve"][t]
            <= first["p90_curve"][t]
        )
    assert first["cvar_95"] >= first["var_95"] >= 0
    assert 0 <= first["prob_loss"] <= 1
    assert first["prob_drawdown_10"] >= first["prob_drawdown_20"] >= 0

    normal = run_portfolio_monte_carlo(
        hist, horizon_days=20, num_paths=100, seed=7, mode="normal", include_sample_paths=True
    )
    assert len(normal["sample_paths"]) == 20
    assert len(normal["sample_paths"][0]) == 21

    # Extreme negative distribution -> high loss probability and VaR/CVaR.
    crash = [-0.05, -0.04, -0.06, -0.03, -0.07]
    res = run_portfolio_monte_carlo(crash, horizon_days=20, num_paths=100, seed=1)
    assert res["prob_loss"] > 0.9
    assert res["var_95"] > 0

    with pytest.raises(ValueError):
        run_portfolio_monte_carlo([0.01], seed=1)
    with pytest.raises(ValueError):
        run_portfolio_monte_carlo(hist, mode="unknown")
