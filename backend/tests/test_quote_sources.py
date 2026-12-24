"""DB-free tests for Phase T quote source parsing, session windows and fallback."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.providers.mock import MockMarketDataProvider
from app.services.quote_sources import (
    QuoteSourceManager,
    canonical_symbol,
    fetch_source_quotes,
    is_trading_session,
    normalize_symbol,
    parse_sina_response,
    parse_tencent_response,
)

SH = ZoneInfo("Asia/Shanghai")


def tencent_line() -> str:
    fields = ["0"] * 40
    fields[1] = "浦发银行"
    fields[2] = "600000"
    fields[3] = "10.50"
    fields[4] = "10.00"
    fields[6] = "100"
    fields[30] = "20261224150000"
    fields[32] = "5.00"
    fields[36] = "12345"
    return f'v_sh600000="{"~".join(fields)}";'


def sina_line() -> str:
    fields = ["0"] * 33
    fields[0] = "浦发银行"
    fields[2] = "10.00"
    fields[3] = "10.50"
    fields[8] = "12345"
    fields[30] = "2026-12-24"
    fields[31] = "15:00:00"
    return f'var hq_str_sh600000="{",".join(fields)}";'


def test_normalize_symbol_formats():
    assert normalize_symbol("600000") == ("600000", "SH")
    assert normalize_symbol("600000.SH") == ("600000", "SH")
    assert normalize_symbol("sh600000") == ("600000", "SH")
    assert normalize_symbol("000001.SZ") == ("000001", "SZ")
    assert normalize_symbol("300750") == ("300750", "SZ")
    assert normalize_symbol("830001") == ("830001", "BJ")
    assert canonical_symbol("sh600000") == "600000.SH"
    with pytest.raises(ValueError):
        normalize_symbol("")
    with pytest.raises(ValueError):
        normalize_symbol("abc")


def test_parse_tencent_and_sina_payloads():
    tc = parse_tencent_response(tencent_line())
    quote = tc["600000.SH"]
    assert quote.name == "浦发银行"
    assert quote.price == pytest.approx(10.5)
    assert quote.change_pct == pytest.approx(5.0)
    assert quote.volume == pytest.approx(12345)
    assert quote.timestamp == "2026-12-24T15:00:00+08:00"
    assert quote.source == "tencent"

    sn = parse_sina_response(sina_line())
    sq = sn["600000.SH"]
    assert sq.name == "浦发银行"
    assert sq.price == pytest.approx(10.5)
    assert sq.change_pct == pytest.approx(5.0)
    assert sq.volume == pytest.approx(12345)
    assert sq.timestamp == "2026-12-24T15:00:00+08:00"
    assert sq.source == "sina"

    # Index layout (short Sina fields).
    idx = parse_sina_response('var hq_str_sh000001="上证指数,3100.0,12.5,0.40,999,1";')
    assert idx["000001.SH"].price == pytest.approx(3100.0)
    assert idx["000001.SH"].change_pct == pytest.approx(0.40)
    assert idx["000001.SH"].volume == pytest.approx(999)

    # Malformed / zero-price rows are skipped.
    bad = parse_tencent_response('v_sh600000="1~x~600000~0~10~0";')
    assert bad == {}
    assert parse_sina_response("not-a-quote") == {}


def test_trading_session_windows():
    cases = [
        ((9, 14), False),
        ((9, 15), True),
        ((11, 30), True),
        ((11, 31), False),
        ((13, 0), True),
        ((15, 5), True),
        ((15, 6), False),
    ]
    for (hour, minute), expected in cases:
        moment = datetime(2026, 12, 24, hour, minute, tzinfo=SH)
        assert is_trading_session(moment) is expected
    assert is_trading_session(datetime(2026, 12, 26, 10, 0, tzinfo=SH)) is False


def test_source_manager_degrades_to_sina_after_three_failures():
    calls: list[str] = []

    def fake_http(url: str, headers: dict[str, str], timeout: float) -> str:
        calls.append(url)
        if "qt.gtimg.cn" in url:
            return 'v_sh600000="";'
        assert "hq.sinajs.cn" in url
        assert headers.get("Referer") == "https://finance.sina.com.cn"
        return sina_line()

    manager = QuoteSourceManager(failure_threshold=3, http_fetch=fake_http)
    symbols = ["600000.SH"]
    first, source = manager.fetch(symbols)
    assert first == {} and source == "tencent" and manager.primary_failures == 1
    second, _ = manager.fetch(symbols)
    assert second == {} and manager.primary_failures == 2
    third, source = manager.fetch(symbols)
    assert third["600000.SH"].price == pytest.approx(10.5)
    assert source == "sina" and manager.active_source == "sina"
    assert sum(1 for u in calls if "qt.gtimg.cn" in u) == 3
    assert sum(1 for u in calls if "hq.sinajs.cn" in u) == 1
    # Subsequent calls go straight to Sina.
    fourth, source = manager.fetch(symbols)
    assert fourth and source == "sina"
    assert sum(1 for u in calls if "qt.gtimg.cn" in u) == 3


def test_fetch_source_quotes_batches_and_validates_source():
    urls: list[str] = []

    def fake_http(url: str, headers: dict[str, str], timeout: float) -> str:
        urls.append(url)
        return tencent_line()

    result = fetch_source_quotes(
        ["600000.SH", "sh600000", "000001.SZ"], source="tencent", http_fetch=fake_http
    )
    assert "600000.SH" in result
    assert "sh600000,sz000001" in urls[0]
    assert fetch_source_quotes([], source="tencent") == {}
    with pytest.raises(ValueError):
        fetch_source_quotes(["600000"], source="unknown")


def test_mock_provider_simulated_quotes_are_deterministic_and_offline():
    provider = MockMarketDataProvider()
    first = provider.get_simulated_quotes(["600000.SH", "000001.SZ"])
    second = provider.get_simulated_quotes(["600000.SH", "000001.SZ"])
    assert first == second
    assert [q["symbol"] for q in first] == ["600000.SH", "000001.SZ"]
    for quote in first:
        assert quote["source"] == "mock"
        assert quote["price"] > 0
        assert quote["timestamp"] == "2026-06-30T15:00:00+08:00"
    assert len(provider.get_simulated_quotes()) == 18
