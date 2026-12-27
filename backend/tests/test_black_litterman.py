"""A19: pure-Python Black-Litterman posterior optimizer core."""

from __future__ import annotations

import math

import pytest

from app.domain.black_litterman import (
    BLView,
    compute_black_litterman_posterior,
    compute_implied_equilibrium_returns,
    mat_invert,
    mat_mul,
    solve_bl_weights,
)


def _cov():
    return [[0.0004, 0.0001, 0.00005], [0.0001, 0.0003, 0.00008], [0.00005, 0.00008, 0.0005]]


def test_matrix_and_singular_protection():
    a = [[2.0, 1.0], [1.0, 3.0]]
    inv = mat_invert(a)
    prod = mat_mul(a, inv)
    assert prod[0][0] == pytest.approx(1.0, abs=1e-6)
    assert prod[1][1] == pytest.approx(1.0, abs=1e-6)
    singular = mat_invert([[1.0, 1.0], [1.0, 1.0]])
    assert all(math.isfinite(v) for row in singular for v in row)


def test_black_litterman_views_and_degenerate_cases():
    cov = _cov()
    w_mkt = {"A": 0.5, "B": 0.3, "C": 0.2}
    pi = compute_implied_equilibrium_returns(cov, w_mkt, risk_aversion=2.5)
    assert set(pi) == set(w_mkt)
    assert all(abs(v) < 0.01 for v in pi.values())

    no_views = compute_black_litterman_posterior(cov, pi, [])
    assert no_views["posterior_returns"] == {k: pytest.approx(v, abs=1e-7) for k, v in pi.items()}

    abs_view = [BLView(kind="absolute", symbol="A", expected_return=0.12, confidence=0.8)]
    post_abs = compute_black_litterman_posterior(cov, pi, abs_view)
    assert post_abs["posterior_returns"]["A"] > pi["A"]
    assert post_abs["posterior_returns"]["A"] < 0.12
    # Correlated spillover is ordered by covariance with the viewed asset.
    assert (
        post_abs["posterior_returns"]["A"] - pi["A"]
        > post_abs["posterior_returns"]["B"] - pi["B"]
        > post_abs["posterior_returns"]["C"] - pi["C"]
        > 0
    )

    rel_view = [
        BLView(
            kind="relative", outperform="A", underperform="B", expected_return=0.04, confidence=0.8
        )
    ]
    post_rel = compute_black_litterman_posterior(cov, pi, rel_view)
    gap_before = pi["A"] - pi["B"]
    gap_after = post_rel["posterior_returns"]["A"] - post_rel["posterior_returns"]["B"]
    assert gap_after > gap_before
    assert gap_after < 0.04

    multi = compute_black_litterman_posterior(cov, pi, [abs_view[0], rel_view[0]], tau=0.05)
    assert len(multi["views"]) == 2
    assert multi["posterior_returns"]["A"] > pi["A"]

    weights = solve_bl_weights(
        ["A", "B", "C"],
        post_abs["posterior_returns"],
        post_abs["posterior_covariance"],
        max_weight=0.7,
    )
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-6)
    assert max(weights.values()) <= 0.7 + 1e-6
    assert weights["A"] > weights["B"]

    with pytest.raises(ValueError):
        compute_black_litterman_posterior(cov, pi, [BLView("absolute", 0.1, 0.5, symbol="UNKNOWN")])
    with pytest.raises(ValueError):
        compute_implied_equilibrium_returns(cov, w_mkt, risk_aversion=0)
