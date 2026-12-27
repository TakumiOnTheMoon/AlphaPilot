"""A11: pure-Python covariance shrinkage and portfolio optimizer core."""

from __future__ import annotations

import math

import pytest

from app.domain.portfolio_optimizer import (
    compute_covariance_matrix,
    custom_weights,
    equal_weight,
    factor_score_tilt,
    inverse_volatility,
    min_variance_pgd,
    project_to_capped_simplex,
)


def _assert_valid(weights: dict[str, float]) -> None:
    assert len(weights) > 0
    assert all(v >= -1e-9 for v in weights.values())
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-6)


def test_project_to_capped_simplex():
    assert project_to_capped_simplex([0.2, 0.3, 0.5], 1.0) == pytest.approx([0.2, 0.3, 0.5])
    capped = project_to_capped_simplex([0.9, 0.1, 0.0], 0.4)
    assert sum(capped) == pytest.approx(1.0, abs=1e-6)
    assert max(capped) <= 0.4 + 1e-6
    assert capped == pytest.approx([0.4, 0.35, 0.25], abs=1e-4)
    with pytest.raises(ValueError):
        project_to_capped_simplex([0.1, 0.2, 0.3], 0.3)


def test_covariance_shrinkage_and_zero_variance():
    data = [[1.0, -1.0, 1.0, -1.0], [2.0, -2.0, 2.0, -2.0]]
    full = compute_covariance_matrix(data, shrinkage=0.0)
    shrunk = compute_covariance_matrix(data, shrinkage=1.0)
    assert full[0][0] == pytest.approx(4 / 3, abs=1e-6)
    assert full[0][1] == pytest.approx(8 / 3, abs=1e-6)
    assert shrunk[0][1] == 0.0
    assert shrunk[0][0] == pytest.approx(full[0][0], abs=1e-6)
    partial = compute_covariance_matrix(data, shrinkage=0.1)
    assert partial[0][1] == pytest.approx(0.9 * full[0][1], abs=1e-6)

    flat = compute_covariance_matrix([[0.0, 0.0], [1.0, 2.0]])
    assert flat[0][0] > 0 and flat[0][1] == 0.0
    short = compute_covariance_matrix([[0.1], [0.2]])
    assert short[0][0] > 0 and short[0][1] == 0.0
    with pytest.raises(ValueError):
        compute_covariance_matrix(data, shrinkage=1.5)


def test_solvers_and_analytic_min_variance():
    syms = ["A", "B", "C"]
    _assert_valid(equal_weight(syms))
    cov = compute_covariance_matrix([[0.01, -0.01, 0.02], [0.02, 0.02, -0.01], [-0.01, 0.01, 0.0]])
    _assert_valid(inverse_volatility(syms, cov))
    _assert_valid(min_variance_pgd(syms, cov, max_weight=0.5))
    assert max(min_variance_pgd(syms, cov, max_weight=0.5).values()) <= 0.5 + 1e-6

    # Analytic solution for diag(4,1): w = (1/4, 1) / (1/4 + 1) = (0.2, 0.8)
    diag = [[4.0, 0.0], [0.0, 1.0]]
    mv = min_variance_pgd(["A", "B"], diag)
    assert mv["A"] == pytest.approx(0.2, abs=1e-4)
    assert mv["B"] == pytest.approx(0.8, abs=1e-4)

    # Equal variance with correlation 0.99 -> analytic (0.5, 0.5)
    corr = [[1.0, 0.99], [0.99, 1.0]]
    mv2 = min_variance_pgd(["A", "B"], corr)
    assert mv2["A"] == pytest.approx(0.5, abs=1e-4)

    _assert_valid(custom_weights(syms, {"A": 2, "B": 1, "C": 1}))
    with pytest.raises(ValueError):
        custom_weights(syms, {"A": 0, "B": 0, "C": 0})
    with pytest.raises(ValueError):
        custom_weights(syms, {"A": -1, "B": 1})

    tilted = factor_score_tilt(["A", "B"], {"A": 2.0, "B": -2.0}, tilt_strength=0.5)
    assert tilted["A"] > tilted["B"]
    _assert_valid(tilted)
    assert math.isclose(sum(tilted.values()), 1.0, abs_tol=1e-9)


def test_erc_correlation_and_risk_contributions():
    from app.domain.portfolio_optimizer import (
        compute_correlation_matrix,
        compute_risk_contributions,
        equal_risk_contribution,
    )

    syms = ["A", "B", "C"]
    returns = [
        [0.01, -0.01, 0.02, -0.005, 0.008],
        [0.015, -0.008, 0.018, -0.004, 0.006],
        [-0.01, 0.02, -0.005, 0.015, -0.008],
    ]
    corr = compute_correlation_matrix(returns)
    assert len(corr) == 3
    assert all(corr[i][i] == 1.0 for i in range(3))
    assert all(abs(corr[i][j] - corr[j][i]) < 1e-9 for i in range(3) for j in range(3))
    assert corr[0][1] > 0.5
    zero_vol = compute_correlation_matrix([[0.0, 0.0], [0.01, -0.01]])
    assert zero_vol[0][0] == 0.0 and zero_vol[0][1] == 0.0

    cov = compute_covariance_matrix(returns, shrinkage=0.1)
    erc = equal_risk_contribution(syms, cov)
    _assert_valid(erc)
    rc = compute_risk_contributions(syms, erc, cov)
    assert rc["portfolio_volatility"] > 0
    assert abs(sum(rc["rc_pct"].values()) - 1.0) < 1e-6
    for s in syms:
        assert abs(rc["rc_pct"][s] - 1 / 3) < 1e-2
    flat = equal_risk_contribution(["A", "B"], [[0.0, 0.0], [0.0, 0.0]])
    assert flat == pytest.approx({"A": 0.5, "B": 0.5})
