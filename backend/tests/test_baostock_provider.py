"""Offline unit tests for the optional BaoStock fallback adapter (Phase N; no network)."""

from __future__ import annotations

from datetime import UTC, date
from types import SimpleNamespace

import pytest

from app.core.errors import ProviderError, ProviderTimeoutError
from app.providers.baostock_provider import (
    BAOSTOCK_USAGE_BOUNDARY,
    BaoStockProvider,
    _bs_code,
    _result_rows,
)
from app.providers.contracts import MarketDataProvider

FAKE_BARS = {
    "sh.600000": [
        {
            "date": "2026-06-29",
            "code": "sh.600000",
            "open": "10.0",
            "high": "10.5",
            "low": "9.9",
            "close": "10.2",
            "volume": "1000",
            "amount": "10200",
            "adjustflag": "3",
            "tradestatus": "1",
            "pctChg": "1.0",
            "isST": "0",
        },
        {
            "date": "2026-06-30",
            "code": "sh.600000",
            "open": "10.2",
            "high": "10.6",
            "low": "10.1",
            "close": "10.5",
            "volume": "1200",
            "amount": "12600",
            "adjustflag": "3",
            "tradestatus": "0",
            "pctChg": "2.9",
            "isST": "0",
        },
    ],
    "sh.000001": [
        {
            "date": "2026-06-29",
            "code": "sh.000001",
            "open": "3100",
            "high": "3120",
            "low": "3090",
            "close": "3110",
            "volume": "100000",
            "amount": "9e9",
            "pctChg": "0.5",
        },
        {
            "date": "2026-06-30",
            "code": "sh.000001",
            "open": "3110",
            "high": "3150",
            "low": "3105",
            "close": "3140",
            "volume": "110000",
            "amount": "9.5e9",
            "pctChg": "1.0",
        },
    ],
}


class FakeResult:
    """Mimics a BaoStock result-set (fields + next()/get_row_data())."""

    def __init__(self, fields: list[str], rows: list[list[str]]) -> None:
        self.fields = fields
        self._rows = rows
        self._idx = -1
        self.error_code = "0"
        self.error_msg = ""

    def next(self) -> bool:
        self._idx += 1
        return self._idx < len(self._rows)

    def get_row_data(self) -> list[str]:
        return self._rows[self._idx]


def fake_module(**overrides) -> SimpleNamespace:
    captured: list[dict] = []

    def query_history_k_data_plus(
        code: str,
        fields: str,
        start_date: str | None = None,
        end_date: str | None = None,
        frequency: str = "d",
        adjustflag: str = "3",
        **_kwargs,
    ) -> FakeResult:
        captured.append(
            {
                "code": code,
                "fields": fields,
                "start_date": start_date,
                "end_date": end_date,
                "frequency": frequency,
                "adjustflag": adjustflag,
            }
        )
        field_list = fields.split(",")
        rows = [
            [str(row.get(field, "")) for field in field_list] for row in FAKE_BARS.get(code, [])
        ]
        return FakeResult(field_list, rows)

    base = {
        "version": "0.8.9-test",
        "captured": captured,
        "login": lambda: SimpleNamespace(error_code="0", error_msg=""),
        "logout": lambda: SimpleNamespace(error_code="0", error_msg=""),
        "query_history_k_data_plus": query_history_k_data_plus,
        "query_stock_basic": lambda: FakeResult(
            ["code", "code_name", "status"],
            [["sh.600000", "浦发银行", "1"], ["sz.000001", "平安银行", "0"]],
        ),
        "query_trade_dates": lambda start_date=None, end_date=None: FakeResult(
            ["calendar_date", "is_trading_day"],
            [["2026-06-29", "1"], ["2026-06-30", "1"], ["2026-07-04", "0"]],
        ),
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def offline_provider(**kwargs) -> BaoStockProvider:
    kwargs.setdefault("min_interval_seconds", 0)
    return BaoStockProvider(**kwargs)


def test_health_check_without_module_does_not_call_network():
    provider = offline_provider(baostock_module=None)
    status = provider.health_check()
    assert status.healthy is False
    assert "not installed" in status.message


def test_provider_satisfies_market_data_protocol():
    provider = offline_provider(baostock_module=fake_module())
    assert isinstance(provider, MarketDataProvider)
    status = provider.health_check()
    assert status.healthy is True
    assert BAOSTOCK_USAGE_BOUNDARY in status.message


def test_get_daily_bars_maps_rows_and_disclosed_at():
    mod = fake_module()
    provider = offline_provider(baostock_module=mod)
    bars = provider.get_daily_bars("600000", "SH", start=date(2026, 6, 29), end=date(2026, 6, 30))
    assert len(bars) == 2
    first = bars[0]
    assert first.trade_date == date(2026, 6, 29)
    assert first.open == pytest.approx(10.0)
    assert first.close == pytest.approx(10.2)
    assert first.volume == pytest.approx(1000)
    assert first.source == "baostock"
    assert first.adjust_type == "none"
    assert first.disclosed_at is not None
    assert first.disclosed_at.tzinfo is not None
    # conservative disclosure: 17:00 Asia/Shanghai == 09:00 UTC
    assert first.disclosed_at.astimezone(UTC).hour == 9
    # suspended day flagged
    assert bars[1].quality_flags == ("suspended",)
    call = mod.captured[0]
    assert call["code"] == "sh.600000"
    assert call["adjustflag"] == "3"


def test_adjust_mapping_flags():
    mod = fake_module()
    provider = offline_provider(baostock_module=mod)
    provider.get_daily_bars("600000", "SH", adjust="qfq")
    provider.get_daily_bars("600000", "SH", adjust="hfq")
    assert mod.captured[0]["adjustflag"] == "2"
    assert mod.captured[1]["adjustflag"] == "1"
    with pytest.raises(ProviderError):
        provider.get_daily_bars("600000", "SH", adjust="bogus")


def test_index_daily_bars_uses_index_fields():
    mod = fake_module()
    provider = offline_provider(baostock_module=mod)
    bars = provider.get_index_daily_bars("000001", "SH")
    assert len(bars) >= 2
    assert bars[0].code == "000001"
    assert bars[0].close == pytest.approx(3110.0)
    assert bars[0].source == "baostock"
    assert "tradestatus" not in mod.captured[0]["fields"]
    assert mod.captured[0]["code"] == "sh.000001"


def test_missing_module_raises_provider_error_with_diagnostics():
    provider = offline_provider(baostock_module=None)
    with pytest.raises(ProviderError):
        provider.get_daily_bars("600000", "SH")
    assert provider.diagnostics["failures"] >= 1
    assert "not installed" in (provider.diagnostics["last_error"] or "")


def test_timeout_classified_and_counted():
    def boom(*_args, **_kwargs):
        raise TimeoutError("timed out waiting for baostock")

    provider = offline_provider(baostock_module=fake_module(query_history_k_data_plus=boom))
    with pytest.raises(ProviderTimeoutError):
        provider.get_daily_bars("600000", "SH")
    assert provider.diagnostics["failures"] >= 1


def test_login_failure_raises():
    mod = fake_module(login=lambda: SimpleNamespace(error_code="1", error_msg="bad auth"))
    provider = offline_provider(baostock_module=mod)
    with pytest.raises(ProviderError):
        provider.get_daily_bars("600000", "SH")


def test_list_instruments_and_trading_days():
    provider = offline_provider(baostock_module=fake_module())
    insts = provider.list_instruments()
    assert len(insts) == 2
    assert insts[0].code == "600000"
    assert insts[0].exchange == "SH"
    assert insts[0].source == "baostock"
    assert insts[1].listing_status == "delisted"
    days = provider.trading_days(date(2026, 6, 29), date(2026, 7, 4))
    assert days == {date(2026, 6, 29), date(2026, 6, 30)}


def test_result_rows_handles_error_code_and_list_fixture():
    err = SimpleNamespace(error_code="10001001", error_msg="bad", fields=[], next=None)
    with pytest.raises(ProviderError):
        _result_rows(err)
    rows = _result_rows([{"date": "2026-06-29", "close": "10"}])
    assert rows == [{"date": "2026-06-29", "close": "10"}]


def test_bs_code_format():
    assert _bs_code("600000", "SH") == "sh.600000"
    assert _bs_code("000001", "SZ") == "sz.000001"
    assert _bs_code("430047", "BJ") == "bj.430047"


def test_fallback_provider_gating_defaults_off(monkeypatch):
    from app.core.config import get_settings
    from app.worker.market_sync import _make_fallback_provider

    monkeypatch.delenv("MARKET_DATA_FALLBACK_PROVIDER", raising=False)
    get_settings.cache_clear()
    assert _make_fallback_provider() is None

    monkeypatch.setenv("MARKET_DATA_FALLBACK_PROVIDER", "baostock")
    try:
        get_settings.cache_clear()
        fb = _make_fallback_provider()
        assert isinstance(fb, BaoStockProvider)
    finally:
        monkeypatch.delenv("MARKET_DATA_FALLBACK_PROVIDER", raising=False)
        get_settings.cache_clear()
