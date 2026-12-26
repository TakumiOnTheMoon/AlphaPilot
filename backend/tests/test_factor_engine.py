"""A10: pure-Python cross-sectional multi-factor scoring engine."""

from __future__ import annotations

import pytest

from app.domain.factor_engine import (
    DEFAULT_ENGINE_WEIGHTS,
    FACTOR_NAMES,
    normalize_engine_weights,
    normalize_factor_values,
    score_universe,
)


def test_normalize_factor_values_directions_and_missing():
    assert normalize_factor_values([None, None]) == [None, None]
    assert normalize_factor_values([5.0, 5.0, 5.0]) == [0.0, 0.0, 0.0]
    assert normalize_factor_values([5.0, 5.0], method="minmax") == [0.0, 0.0]

    z = normalize_factor_values([1.0, 2.0, 3.0, None], method="zscore")
    assert z[3] is None
    assert z[0] < z[1] < z[2]
    inv = normalize_factor_values([1.0, 2.0, 3.0], method="zscore", higher_is_better=False)
    assert inv[0] > inv[1] > inv[2]

    mm = normalize_factor_values([10.0, 20.0, 30.0], method="minmax")
    assert mm == [0.0, 0.5, 1.0]
    mm_inv = normalize_factor_values([10.0, 20.0, 30.0], method="minmax", higher_is_better=False)
    assert mm_inv == [0.0, -0.5, -1.0]


def test_zscore_winsorize_extreme():
    out = normalize_factor_values([1.0] * 100 + [10000.0], method="zscore")
    assert all(v is not None and -3.0 <= v <= 3.0 for v in out)
    assert out[-1] == 3.0


def test_score_universe_missing_weight_renorm_and_filters():
    rows = [
        {"symbol": "A", "factors": {"sharpe": 1.5, "max_drawdown": 10.0, "signal_confluence": 4}},
        {"symbol": "B", "factors": {"sharpe": 0.2, "max_drawdown": 30.0, "signal_confluence": 1}},
        {
            "symbol": "C",
            "factors": {"sharpe": None, "max_drawdown": None, "signal_confluence": None},
        },
    ]
    # Only sharpe and signal_confluence have variance; missing factors are renormalized.
    result = score_universe(rows, {"sharpe": 1.0, "signal_confluence": 1.0}, "zscore")
    assert result.filtered_out_count == 0
    assert result.scored_rows[0]["rank"] == 1
    assert result.scored_rows[0]["symbol"] == "A"
    assert result.factor_coverage["sharpe"] == pytest.approx(2 / 3, abs=0.01)
    assert result.factor_coverage["alpha"] == 0.0
    assert result.weights["sharpe"] == pytest.approx(0.5)

    filtered = score_universe(
        rows, DEFAULT_ENGINE_WEIGHTS, "minmax", {"min_sharpe": 0.5, "min_confluence": 2}
    )
    assert filtered.filtered_out_count == 2
    assert sum(1 for r in filtered.scored_rows if r["passed_filters"]) == 1
    assert (
        filtered.scored_rows[0]["rank"] == 1
        if filtered.scored_rows[0]["passed_filters"]
        else filtered.scored_rows[1]["rank"] == 1
    )

    with pytest.raises(ValueError):
        normalize_engine_weights({"sharpe": 0.0, "alpha": 0.0})
    with pytest.raises(ValueError):
        score_universe(rows, {"unknown": 1.0})
    assert len(FACTOR_NAMES) == 6
