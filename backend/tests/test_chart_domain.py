"""DB-free unit tests for Phase Q Stage 2 chart helpers (MA / range / markers)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.chart import (
    MA_WINDOWS,
    ChartBarInput,
    ChartTradeInput,
    align_trade_markers,
    build_chart_series,
    compute_moving_averages,
    normalize_range_key,
)


def _bars(n: int = 80) -> list[ChartBarInput]:
    start = date(2026, 1, 1)
    out: list[ChartBarInput] = []
    for i in range(n):
        d = start + timedelta(days=i)
        close = 10.0 + i * 0.1
        out.append(
            ChartBarInput(
                trade_date=d,
                open=close - 0.1,
                high=close + 0.2,
                low=close - 0.2,
                close=close,
                volume=1000 + i,
                amount=(1000 + i) * close,
                source="mock",
                quality_status="ok",
            )
        )
    return out


def test_moving_averages_and_windows():
    closes = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    ma3 = compute_moving_averages(closes, (3,))[3]
    assert ma3 == [None, None, 2.0, 3.0, 4.0, 5.0]
    all_ma = compute_moving_averages(closes, MA_WINDOWS)
    assert all_ma[5] == [None, None, None, None, 3.0, 4.0]
    assert all_ma[10] == [None] * 6
    with pytest.raises(ValueError, match="大于 0"):
        compute_moving_averages(closes, (0,))


def test_range_slicing_keeps_full_history_for_moving_averages():
    bars = _bars(100)
    latest = bars[-1].trade_date
    series_6m = build_chart_series(bars, range_key="6m")
    assert series_6m.range_key == "6m"
    assert len(series_6m.bars) == 100  # 100 calendar days < 180-day window
    assert series_6m.start_date == bars[0].trade_date
    assert series_6m.end_date == latest
    assert series_6m.bars[-1].moving_averages[5] is not None
    assert series_6m.bars[-1].moving_averages[60] is not None
    assert series_6m.bars[0].moving_averages[60] is None  # first bar has no MA60

    series_1m = build_chart_series(bars, range_key="1m")
    assert len(series_1m.bars) <= 31
    assert len(series_1m.bars) < len(series_6m.bars)
    # MA values still use the full history before the displayed cutoff.
    assert series_1m.bars[0].moving_averages[20] is not None
    assert series_1m.bars[0].moving_averages[60] is not None

    assert normalize_range_key("1Y") == "1y"
    assert normalize_range_key(None) == "6m"
    with pytest.raises(ValueError, match="不支持的图表周期"):
        build_chart_series(bars, range_key="5y")
    empty = build_chart_series([], range_key="1m")
    assert empty.bars == [] and empty.start_date is None and empty.end_date is None


def test_marker_alignment_next_trading_day_and_bounds():
    # Deliberately skip the weekend (Jan 3-4) to exercise next-trading-day alignment.
    bars = build_chart_series(
        [
            ChartBarInput(date(2026, 1, 1), 10, 10.2, 9.8, 10.0, 1000),
            ChartBarInput(date(2026, 1, 2), 10.1, 10.3, 9.9, 10.1, 1000),
            ChartBarInput(date(2026, 1, 5), 10.2, 10.4, 10.0, 10.2, 1000),
            ChartBarInput(date(2026, 1, 6), 10.3, 10.5, 10.1, 10.3, 1000),
        ]
    ).bars
    trades = [
        ChartTradeInput(tx_id=1, trade_date=date(2026, 1, 2), side="B", price=10.1, quantity=100),
        ChartTradeInput(tx_id=2, trade_date=date(2026, 1, 3), side="S", price=0.0, quantity=50),
        ChartTradeInput(tx_id=3, trade_date=date(2025, 12, 31), side="B", price=9.0, quantity=10),
        ChartTradeInput(tx_id=4, trade_date=date(2026, 1, 7), side="S", price=12.0, quantity=10),
    ]
    markers = align_trade_markers(trades, bars)
    assert [m.tx_id for m in markers] == [1, 2]
    assert markers[0].trade_date == date(2026, 1, 2)
    assert markers[0].side == "B" and markers[0].quantity == 100
    # Saturday transaction is aligned to the next available trading day.
    assert markers[1].trade_date == date(2026, 1, 5)
    assert markers[1].side == "S"
    assert markers[1].price == pytest.approx(10.2)  # zero price falls back to close
    assert align_trade_markers(trades, []) == []


def test_chart_route_registered():
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/securities/{security_id}/chart-data" in paths
