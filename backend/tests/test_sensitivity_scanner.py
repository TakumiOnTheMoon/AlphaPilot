"""A17: pure-Python 2D parameter sensitivity scanner."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.sensitivity_scanner import robustness_score, scan_parameter_grid


def _dates_prices(n_days: int = 80):
    dates = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(n_days)]
    prices = {
        "A": [100.0 * (1.0 + 0.006 * (i % 7) - 0.002 * (i % 3)) for i in range(n_days)],
        "B": [100.0 * (1.0 - 0.004 * (i % 5) + 0.003 * (i % 4)) for i in range(n_days)],
    }
    return dates, prices


def test_robustness_prefers_plateau_over_isolated_spike():
    grid = [
        [1.0, 1.0, 1.0],
        [1.0, 3.0, 1.0],
        [1.0, 1.0, 1.0],
    ]
    # Isolated spike has low neighborhood mean and high dispersion.
    plateau = robustness_score(grid, 0, 0)
    spike = robustness_score(grid, 1, 1)
    assert plateau > spike > 0
    assert spike < 1.0


def test_scan_parameter_grid_dimensions_and_validation():
    dates, prices = _dates_prices()
    res = scan_parameter_grid(
        dates,
        prices,
        "lookback_days",
        [20, 40, 60],
        "rebalance_freq",
        ["monthly", "quarterly"],
        {"symbols": ["A", "B"]},
    )
    assert len(res["sharpe_matrix"]) == 2
    assert all(len(r) == 3 for r in res["sharpe_matrix"])
    assert len(res["return_matrix"]) == 2 and len(res["drawdown_matrix"]) == 2
    assert len(res["cells"]) == 6
    assert res["best_cell"]["sharpe"] == max(c["sharpe"] for c in res["cells"])
    assert res["most_robust_cell"]["robustness_score"] == max(
        c["robustness_score"] for c in res["cells"]
    )
    assert res["x_param"] == "lookback_days" and res["y_param"] == "rebalance_freq"

    with pytest.raises(ValueError):
        scan_parameter_grid(
            dates, prices, "unknown", [20], "max_weight", [0.5], {"symbols": ["A", "B"]}
        )
    with pytest.raises(ValueError):
        scan_parameter_grid(
            dates,
            prices,
            "lookback_days",
            [20] * 7,
            "max_weight",
            [0.5] * 6,
            {"symbols": ["A", "B"]},
        )
    with pytest.raises(ValueError):
        scan_parameter_grid(
            dates[:10], prices, "lookback_days", [20], "max_weight", [0.6], {"symbols": ["A", "B"]}
        )
    with pytest.raises(ValueError):
        scan_parameter_grid(
            dates, prices, "lookback_days", [20], "lookback_days", [40], {"symbols": ["A", "B"]}
        )
