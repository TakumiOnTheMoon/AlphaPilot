"""DB-free unit tests for Phase W per-symbol analytics snapshot computation."""

from __future__ import annotations

from app.domain.analytics import (
    AnalyticsBar,
    compute_bollinger_position,
    compute_ma_alignment,
    compute_rsi,
    compute_symbol_analytics,
)


def _bars(closes: list[float]) -> list[AnalyticsBar]:
    return [AnalyticsBar(trade_date=f"2026-01-{i + 1:02d}", close=c) for i, c in enumerate(closes)]


def test_compute_symbol_analytics_empty_and_short():
    empty = compute_symbol_analytics("1", [])
    assert empty.bar_count == 0
    assert empty.annualized_volatility_pct is None
    assert empty.rsi_14 is None
    short = compute_symbol_analytics("1", _bars([10.0, 10.5]))
    assert short.bar_count == 2
    # volatility needs >=2 returns (3 closes) -> None with only 2 closes
    assert short.annualized_volatility_pct is None
    assert short.ma_alignment is None


def test_compute_symbol_analytics_trending_uptrend():
    closes = [10.0 + i * 0.5 for i in range(80)]
    res = compute_symbol_analytics("1", _bars(closes))
    assert res.bar_count == 80
    assert res.ma_alignment == "bullish"
    assert res.trend_score is not None and res.trend_score > 0
    assert res.max_drawdown_pct == 0.0
    assert res.rsi_14 is not None and res.rsi_14 > 70
    assert res.bollinger_position is not None and res.bollinger_position > 0.5


def test_compute_symbol_analytics_downtrend_and_beta():
    closes = [40.0 - i * 0.4 for i in range(80)]
    res = compute_symbol_analytics("1", _bars(closes))
    assert res.ma_alignment == "bearish"
    assert res.trend_score is not None and res.trend_score < 0
    assert res.max_drawdown_pct is not None and res.max_drawdown_pct > 0
    assert res.rsi_14 is not None and res.rsi_14 < 30
    # Beta against a perfectly correlated benchmark should be ~1.
    beta = compute_symbol_analytics("1", _bars(closes), benchmark_closes=closes).beta
    assert beta is not None and abs(beta - 1.0) < 1e-6


def test_rsi_bollinger_and_ma_alignment_edge_cases():
    assert compute_rsi([10.0] * 20, 14) == 50.0
    assert compute_rsi([10.0] * 5, 14) is None
    # Constant series => zero std => neutral 0.5 bollinger position.
    assert compute_bollinger_position([10.0] * 25) == 0.5
    assert compute_bollinger_position([10.0] * 5, 20) is None
    alignment, *_ = compute_ma_alignment([10.0] * 25)
    assert alignment == "mixed"
