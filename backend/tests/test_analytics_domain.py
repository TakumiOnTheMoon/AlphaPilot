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


def _bars_dated(pairs: list[tuple[str, float]]) -> list[AnalyticsBar]:
    return [AnalyticsBar(trade_date=d, close=c) for d, c in pairs]


def _date_series(start_day: int, closes: list[float]) -> list[tuple[str, float]]:
    return [(f"2026-01-{start_day + i:02d}", c) for i, c in enumerate(closes)]


def test_benchmark_positive_and_negative_correlation():
    sym = [10.0 + i * 0.5 for i in range(40)]
    bench = [20.0 + i * 1.0 for i in range(40)]
    pairs_sym = _date_series(1, sym)
    pairs_bench = _date_series(1, bench)
    pos = compute_symbol_analytics(
        "1",
        _bars_dated(pairs_sym),
        benchmark_bars=_bars_dated(pairs_bench),
        benchmark_symbol="000001",
    )
    assert pos.beta is not None and pos.beta > 0
    assert pos.correlation_to_benchmark is not None and pos.correlation_to_benchmark > 0.9
    assert pos.alpha_annualized is not None
    assert pos.benchmark_window_days == 40

    # Negative correlation: benchmark returns are the negative of the symbol returns.
    sym_ret = [(sym[i] - sym[i - 1]) / sym[i - 1] for i in range(1, len(sym))]
    bench_neg = [50.0]
    for r in sym_ret:
        bench_neg.append(bench_neg[-1] * (1 - r))
    neg = compute_symbol_analytics(
        "1",
        _bars_dated(pairs_sym),
        benchmark_bars=_bars_dated(_date_series(1, bench_neg)),
        benchmark_symbol="000002",
    )
    assert neg.correlation_to_benchmark is not None and neg.correlation_to_benchmark < -0.9
    assert neg.beta is not None and neg.beta < 0


def test_benchmark_zero_variance_and_insufficient_overlap():
    sym = [10.0 + i * 0.5 for i in range(40)]
    # Constant benchmark => zero variance => None (no division by zero).
    const_bench = [25.0] * 40
    res = compute_symbol_analytics(
        "1",
        _bars_dated(_date_series(1, sym)),
        benchmark_bars=_bars_dated(_date_series(1, const_bench)),
        benchmark_symbol="000003",
    )
    assert res.beta is None
    assert res.correlation_to_benchmark is None
    assert res.alpha_annualized is None

    # Misaligned dates (no overlap) => None.
    disjoint = _date_series(1, sym)
    disjoint_bench = _date_series(1, [20.0 + i for i in range(40)])
    # Shift benchmark dates by 100 days so there is no overlap.
    shifted = [(f"2026-04-{1 + (i % 28):02d}", c) for i, (_, c) in enumerate(disjoint_bench)]
    no_overlap = compute_symbol_analytics(
        "1",
        _bars_dated(disjoint),
        benchmark_bars=_bars_dated(shifted),
        benchmark_symbol="000004",
    )
    assert no_overlap.correlation_to_benchmark is None
    assert no_overlap.beta is None

    # Overlap below the minimum threshold (< 20) => None.
    small_bench = _date_series(1, sym[:10])
    too_short = compute_symbol_analytics(
        "1",
        _bars_dated(_date_series(1, sym)),
        benchmark_bars=_bars_dated(small_bench),
        benchmark_symbol="000005",
    )
    assert too_short.correlation_to_benchmark is None
    assert too_short.benchmark_window_days is None
