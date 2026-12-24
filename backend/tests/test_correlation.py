"""DB-free unit tests for Phase R-3 Pearson correlation matrix helpers."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.correlation import (
    CorrelationSeries,
    compute_correlation_matrix,
    pearson_correlation,
)


def series_with_returns(
    sid: int, returns: list[float], *, start: date = date(2026, 1, 1), code: str | None = None
) -> CorrelationSeries:
    closes: dict[date, float] = {start: 100.0}
    price = 100.0
    for i, ret in enumerate(returns, start=1):
        price *= 1 + ret
        closes[start + timedelta(days=i)] = price
    return CorrelationSeries(
        security_id=sid, code=code or f"60000{sid}", name=f"标的{sid}", closes_by_date=closes
    )


def test_pearson_correlation_basic_and_zero_variance():
    assert pearson_correlation([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]) == pytest.approx(1.0)
    assert pearson_correlation([1.0, 2.0, 3.0], [3.0, 2.0, 1.0]) == pytest.approx(-1.0)
    assert pearson_correlation([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) is None
    assert pearson_correlation([1.0], [1.0]) is None
    assert pearson_correlation([1.0, 2.0], [1.0, 2.0, 3.0]) is None


def test_correlation_matrix_symmetric_alignment_and_high_pairs():
    a = series_with_returns(1, [0.01, -0.02, 0.03, 0.01, -0.01])
    b = series_with_returns(2, [0.0101, -0.0201, 0.0301, 0.0102, -0.0099])
    c = series_with_returns(3, [0.05, 0.04, -0.03, -0.02, 0.01])
    result = compute_correlation_matrix([a, b, c], window=5)
    assert result.insufficient_data is False
    assert result.returns_used == 5
    assert result.common_dates == 6
    assert result.start_date == date(2026, 1, 1)
    assert result.end_date == date(2026, 1, 6)
    n = len(result.symbols)
    assert n == 3
    for i in range(n):
        assert result.matrix[i][i] == 1.0
        for j in range(n):
            assert result.matrix[i][j] == result.matrix[j][i]
    assert result.matrix[0][1] == pytest.approx(1.0, abs=0.001)
    pair_ids = {(p.a_security_id, p.b_security_id) for p in result.high_correlation_pairs}
    assert (1, 2) in pair_ids
    assert all(p.correlation > 0.7 for p in result.high_correlation_pairs)


def test_correlation_aligns_strictly_on_common_dates():
    start = date(2026, 1, 1)
    a = CorrelationSeries(
        1,
        code="A",
        name="A",
        closes_by_date={
            start: 10.0,
            start + timedelta(days=1): 11.0,
            start + timedelta(days=2): 12.0,
            start + timedelta(days=3): 13.0,
        },
    )
    b = CorrelationSeries(
        2,
        code="B",
        name="B",
        closes_by_date={
            start: 20.0,
            start + timedelta(days=1): 22.0,
            # missing day 2
            start + timedelta(days=3): 26.0,
        },
    )
    result = compute_correlation_matrix([a, b], window=10)
    # Common valid dates: day 0, day 1, day 3 -> only 2 returns (still sufficient).
    assert result.common_dates == 3
    assert result.returns_used == 2
    assert result.matrix[0][1] is not None


def test_correlation_insufficient_data_and_zero_variance():
    short_a = series_with_returns(1, [0.01])
    short_b = series_with_returns(2, [0.02])
    result = compute_correlation_matrix([short_a, short_b], window=10)
    assert result.insufficient_data is True
    assert result.matrix == [[None, None], [None, None]]
    assert result.high_correlation_pairs == []

    flat_a = CorrelationSeries(
        1, code="A", name="A", closes_by_date={date(2026, 1, d): 10.0 for d in (1, 2, 3, 4)}
    )
    moving_b = CorrelationSeries(
        2,
        code="B",
        name="B",
        closes_by_date={
            date(2026, 1, 1): 10.0,
            date(2026, 1, 2): 11.0,
            date(2026, 1, 3): 12.0,
            date(2026, 1, 4): 13.0,
        },
    )
    flat = compute_correlation_matrix([flat_a, moving_b], window=3)
    assert flat.insufficient_data is False
    assert flat.matrix[0][0] == 1.0
    assert flat.matrix[1][1] == 1.0
    assert flat.matrix[0][1] is None


def test_correlation_validation_and_router_registration():
    a = series_with_returns(1, [0.01, 0.02, 0.01])
    with pytest.raises(ValueError):
        compute_correlation_matrix([a])
    with pytest.raises(ValueError):
        compute_correlation_matrix([a, a, a][:2] + [a] * 14)
    with pytest.raises(ValueError):
        compute_correlation_matrix([a, series_with_returns(2, [0.01, 0.02, 0.01])], window=1)

    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/portfolio/correlation" in paths
    assert "/api/v1/market/correlation" in paths
