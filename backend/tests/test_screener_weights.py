"""Phase V Stage 2: DB-free custom screener weight parsing tests."""

from __future__ import annotations

import pytest

from app.api.screener import _parse_custom_weights


def test_parse_custom_weights_normalizes_positive_values():
    weights = _parse_custom_weights(
        '{"momentum": 60, "trend": 20, "volume": 10, "low_volatility": 10}'
    )
    assert weights is not None
    assert weights["momentum"] == pytest.approx(0.6)
    assert weights["trend"] == pytest.approx(0.2)
    assert sum(weights.values()) == pytest.approx(1.0)
    # Partial weights fill remaining factors with 0 and normalize.
    partial = _parse_custom_weights('{"momentum": 3, "trend": 1}')
    assert partial is not None
    assert partial["momentum"] == pytest.approx(0.75)
    assert partial["trend"] == pytest.approx(0.25)
    assert partial["volume"] == 0.0
    assert _parse_custom_weights(None) is None
    assert _parse_custom_weights("  ") is None


@pytest.mark.parametrize(
    "raw",
    [
        "not-json",
        "[1,2,3]",
        '{"momentum": -5, "trend": 10}',
        '{"momentum": 0, "trend": 0}',
        '{"unknown_factor": 10}',
        '{"momentum": "high"}',
    ],
)
def test_parse_custom_weights_rejects_invalid(raw: str):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as excinfo:
        _parse_custom_weights(raw)
    assert excinfo.value.status_code == 422
    assert excinfo.value.detail["error"]["code"] == "validation_error"
