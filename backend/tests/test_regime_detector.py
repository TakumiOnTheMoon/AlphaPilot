"""A13: pure-Python Trend x Volatility market regime detector."""

from __future__ import annotations

import pytest

from app.domain.regime_detector import (
    REGIME_NAMES,
    compute_regime_attribution,
    detect_market_regimes,
)


def test_regime_detector_and_attribution():
    from datetime import date, timedelta

    n = 200
    dates = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(n)]
    # Steady uptrend then turbulent decline.
    prices = []
    for i in range(n):
        if i < 100:
            prices.append(100.0 * (1.002**i))
        else:
            prices.append(100.0 * (1.002**100) * (1.0 + (0.02 if i % 2 else -0.03)))
    res = detect_market_regimes(dates, prices, trend_window=20, vol_window=10)
    assert res["has_regime"] is True
    assert len(res["regimes"]) == n
    assert set(res["counts"]) == set(REGIME_NAMES)
    assert sum(res["counts"].values()) == n
    assert res["segments"][0]["start"] == dates[0]
    assert res["segments"][-1]["end"] == dates[-1]
    assert res["current_regime"] in REGIME_NAMES
    # Compressed segments must be contiguous and cover all days.
    assert sum(s["days"] for s in res["segments"]) == n
    assert res["regimes"][50]["regime"] == "bull_low_vol"

    returns = [0.0] + [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, n)]
    attr = compute_regime_attribution(dates, returns, res["regimes"])
    assert set(attr) == set(REGIME_NAMES)
    assert sum(v["days"] for v in attr.values()) == n
    assert all(0 <= v["share_pct"] <= 100 for v in attr.values())
    assert "bull_low_vol" in attr and attr["bull_low_vol"]["cumulative_return_pct"] > 0

    short = detect_market_regimes(dates[:10], prices[:10])
    assert short["has_regime"] is False
    assert short["reason"] and short["segments"] == []
    with pytest.raises(ValueError):
        detect_market_regimes(dates[:5], prices[:10])
