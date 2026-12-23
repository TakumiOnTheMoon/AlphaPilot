"""DB-free unit tests for the deterministic mock provider (Phase B)."""

from __future__ import annotations

from datetime import date

from app.providers.mock import (
    MOCK_LAST_DATE,
    MOCK_TRADING_DAYS,
    MockMarketDataProvider,
)


def test_mock_has_15_stocks_and_3_indices():
    p = MockMarketDataProvider()
    insts = p.list_instruments()
    stocks = [i for i in insts if i.security_type == "stock"]
    indices = [i for i in insts if i.security_type == "index"]
    assert len(stocks) == 15
    assert len(indices) == 3
    # across multiple industries
    industries = {i.industry for i in stocks}
    assert len(industries) >= 8


def test_mock_has_120_plus_trading_days():
    p = MockMarketDataProvider()
    bars = p.get_daily_bars("600000", "SH")
    assert len(bars) >= 120
    assert bars[-1].trade_date == MOCK_LAST_DATE
    assert MOCK_TRADING_DAYS >= 120


def test_mock_deterministic():
    p = MockMarketDataProvider()
    a = p.get_daily_bars("600519", "SH")
    b = p.get_daily_bars("600519", "SH")
    assert [(x.trade_date, x.close) for x in a] == [(x.trade_date, x.close) for x in b]


def test_mock_date_range_filter():
    p = MockMarketDataProvider()
    bars = p.get_daily_bars("600000", "SH", start=date(2026, 1, 1), end=date(2026, 2, 1))
    assert all(date(2026, 1, 1) <= b.trade_date <= date(2026, 2, 1) for b in bars)
    assert len(bars) > 0


def test_mock_contains_anomaly_samples():
    p = MockMarketDataProvider()
    flagged = [
        b
        for code, ex in (("600519", "SH"), ("000001", "SZ"))
        for b in p.get_daily_bars(code, ex)
        if b.quality_flags
    ]
    assert flagged, "mock must include deliberate anomaly samples"
    assert any("ohlc_invalid" in b.quality_flags for b in flagged)
    assert any("zero_volume" in b.quality_flags for b in flagged)
