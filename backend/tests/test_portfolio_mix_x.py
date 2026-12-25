"""DB-free tests for Phase X Stage 5 multi-strategy weight mixer + correlation matrix."""

from __future__ import annotations

import pytest

from app.domain.portfolio_mix import (
    MixStrategyInput,
    mix_strategy_returns,
    normalize_mix_weights,
)


def _returns(n: int, scale: float, phase: float = 0.0) -> list[float]:
    import math

    return [scale * math.sin(i * 0.3 + phase) + 0.001 for i in range(n)]


def test_weight_normalization_and_rejects_all_zero():
    items = [
        MixStrategyInput(strategy="A", label="A", returns=[0.01, -0.02, 0.03], weight=2),
        MixStrategyInput(strategy="B", label="B", returns=[0.02, 0.01, -0.01], weight=1),
    ]
    weights = normalize_mix_weights(items)
    assert weights["A"] == pytest.approx(2 / 3, abs=1e-6)
    assert weights["B"] == pytest.approx(1 / 3, abs=1e-6)
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-6)

    with pytest.raises(ValueError):
        normalize_mix_weights(
            [MixStrategyInput(strategy="A", label="A", returns=[0.0], weight=0.0)]
        )
    with pytest.raises(ValueError):
        normalize_mix_weights(
            [MixStrategyInput(strategy="A", label="A", returns=[0.0], weight=-1.0)]
        )


def test_single_strategy_degenerates_to_itself():
    r = _returns(40, 0.01)
    res = mix_strategy_returns(
        [MixStrategyInput(strategy="ONLY", label="ONLY", returns=r, weight=5)]
    )
    assert res.weights == {"ONLY": 1.0}
    # equity curve = cumulative product of (1 + r)
    expected = 1.0
    for x in r:
        expected *= 1.0 + x
    assert res.equity_curve[-1] == pytest.approx(expected, rel=1e-3)
    # correlation matrix 1x1 diagonal is 1.
    assert res.correlation_matrix["ONLY"]["ONLY"] == 1.0


def test_correlation_matrix_symmetric_and_unit_diagonal():
    a = _returns(50, 0.01, phase=0.0)
    b = _returns(50, 0.01, phase=1.0)
    c = _returns(50, 0.01, phase=2.0)
    res = mix_strategy_returns(
        [
            MixStrategyInput(strategy="A", label="A", returns=a, weight=1),
            MixStrategyInput(strategy="B", label="B", returns=b, weight=1),
            MixStrategyInput(strategy="C", label="C", returns=c, weight=1),
        ]
    )
    assert res.correlation_labels == ["A", "B", "C"]
    for name in ("A", "B", "C"):
        assert res.correlation_matrix[name][name] == 1.0
    for x in ("A", "B", "C"):
        for y in ("A", "B", "C"):
            assert res.correlation_matrix[x][y] == pytest.approx(
                res.correlation_matrix[y][x], abs=1e-9
            )
            assert -1.0 <= res.correlation_matrix[x][y] <= 1.0
    # Equal weights normalize to 1/3 each.
    assert res.weights["A"] == pytest.approx(1 / 3, abs=1e-5)
    assert res.bar_count == 50


def test_mixed_portfolio_metrics_bounded():
    a = _returns(60, 0.02, phase=0.0)
    b = _returns(60, 0.02, phase=3.14)
    res = mix_strategy_returns(
        [
            MixStrategyInput(strategy="A", label="A", returns=a, weight=1),
            MixStrategyInput(strategy="B", label="B", returns=b, weight=1),
        ],
        risk_free_rate=0.02,
    )
    assert res.max_drawdown_pct >= 0
    assert res.bar_count == 60
    assert len(res.equity_curve) == 61
