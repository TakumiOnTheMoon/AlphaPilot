"""Offline unit tests for the optional AKShare adapter (Phase F; no network required)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from app.core.errors import ProviderError, ProviderRateLimitedError, ProviderTimeoutError
from app.providers.akshare import AKSHARE_USAGE_BOUNDARY, AKShareProvider
from app.providers.contracts import BarDTO, MarketDataProvider
from app.providers.factory import get_market_data_provider
from app.providers.governance import ProviderInvoker, RateLimiter, RetryPolicy
from app.providers.mock import MockMarketDataProvider
from app.worker.akshare_ingestion import filter_quality_bars

FAKE_HIST = [
    {
        "日期": "2026-06-29",
        "开盘": 10.0,
        "收盘": 10.2,
        "最高": 10.5,
        "最低": 9.9,
        "成交量": 1000,
        "成交额": 10200,
    },
    {
        "日期": "2026-06-30",
        "开盘": 10.2,
        "收盘": 10.5,
        "最高": 10.6,
        "最低": 10.1,
        "成交量": 1200,
        "成交额": 12600,
    },
]


def fake_module(**overrides) -> SimpleNamespace:
    base = {
        "__version__": "1.14.0-test",
        "stock_zh_a_hist": lambda **kw: list(FAKE_HIST),
        "stock_info_a_code_name": lambda: [{"code": "600000", "name": "浦发银行"}],
        "tool_trade_date_hist_sina": lambda: [
            {"trade_date": "2026-06-29"},
            {"trade_date": "2026-06-30"},
        ],
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def offline_provider(**kwargs) -> AKShareProvider:
    kwargs.setdefault("min_interval_seconds", 0)
    return AKShareProvider(**kwargs)


def offline_invoker() -> ProviderInvoker:
    return ProviderInvoker(
        timeout_seconds=2.0,
        retry=RetryPolicy(max_retries=0, backoff_base=0.0),
        rate_limiter=RateLimiter(permits_per_second=1000.0),
    )


def test_protocol_capabilities_and_usage_boundary():
    provider = offline_provider(akshare_module=fake_module(), invoker=offline_invoker())
    assert isinstance(provider, MarketDataProvider)
    assert "Non-Commercial" in provider.usage_boundary
    assert provider.capabilities.daily_bars is True
    assert provider.capabilities.realtime is False
    assert provider.capabilities.adjust_modes == ("none", "qfq", "hfq")
    hs = provider.health_check()
    assert hs.healthy is True and "Non-Commercial" in hs.message


def test_missing_optional_dependency_is_safe():
    provider = offline_provider(akshare_module=None, invoker=offline_invoker())
    hs = provider.health_check()
    assert hs.healthy is False
    assert "pip install" in hs.message
    with pytest.raises(ProviderError, match="可选依赖未安装"):
        provider.get_daily_bars("600000", "SH")


def test_daily_bars_mapping_and_temporal_semantics():
    provider = offline_provider(akshare_module=fake_module(), invoker=offline_invoker())
    bars = provider.get_daily_bars(
        "600000", "SH", start=date(2026, 6, 1), end=date(2026, 6, 30), adjust="none"
    )
    assert len(bars) == 2
    bar = bars[-1]
    assert bar.trade_date == date(2026, 6, 30)
    assert bar.business_time == date(2026, 6, 30)
    assert bar.disclosed_at == datetime(2026, 6, 30, 17, 0, tzinfo=bar.disclosed_at.tzinfo)
    assert bar.source == "akshare"
    assert bar.source_version == "1.14.0-test"
    assert bar.revision == 0
    assert bar.is_delayed is True
    assert bar.close == 10.5
    assert provider.diagnostics["calls"] == 1


def test_instruments_and_trading_days():
    provider = offline_provider(akshare_module=fake_module(), invoker=offline_invoker())
    instruments = provider.list_instruments()
    assert len(instruments) == 1
    assert instruments[0].code == "600000" and instruments[0].exchange == "SH"
    assert instruments[0].source == "akshare"
    days = provider.trading_days(date(2026, 6, 29), date(2026, 6, 30))
    assert days == {date(2026, 6, 29), date(2026, 6, 30)}


def test_error_handling_and_quality_filter():
    timeout = offline_provider(
        akshare_module=fake_module(
            stock_zh_a_hist=lambda **kw: (_ for _ in ()).throw(TimeoutError("timed out"))
        ),
        invoker=offline_invoker(),
    )
    with pytest.raises(ProviderTimeoutError, match="timed out"):
        timeout.get_daily_bars("600000", "SH")
    assert timeout.diagnostics["failures"] == 1

    limited = offline_provider(
        akshare_module=fake_module(
            stock_zh_a_hist=lambda **kw: (_ for _ in ()).throw(
                RuntimeError("HTTP 429 too many requests")
            )
        ),
        invoker=offline_invoker(),
    )
    with pytest.raises(ProviderRateLimitedError):
        limited.get_daily_bars("600000", "SH")

    bad_schema = offline_provider(
        akshare_module=fake_module(stock_zh_a_hist=lambda **kw: [{"foo": 1}]),
        invoker=offline_invoker(),
    )
    with pytest.raises(ProviderError, match="缺少标准字段"):
        bad_schema.get_daily_bars("600000", "SH")

    good = BarDTO(
        code="600000",
        exchange="SH",
        trade_date=date(2026, 6, 30),
        open=10,
        high=11,
        low=9,
        close=10.5,
        volume=100,
        amount=1050,
        business_time=date(2026, 6, 30),
        disclosed_at=datetime(2026, 6, 30, 17, tzinfo=UTC),
        source="akshare",
        source_version="1.14.0-test",
    )
    bad = BarDTO(
        code="600000",
        exchange="SH",
        trade_date=date(2026, 6, 30),
        open=10,
        high=9,
        low=11,
        close=10.5,
        volume=0,
        amount=0,
        business_time=date(2026, 6, 30),
        disclosed_at=datetime(2026, 6, 30, 17, tzinfo=UTC),
        source="akshare",
        source_version="1.14.0-test",
    )
    accepted, rejected = filter_quality_bars([good, bad])
    assert accepted == [good] and rejected == [bad]


def test_factory_default_mock_and_akshare_optin(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "mock")
    get_settings.cache_clear()
    assert isinstance(get_market_data_provider(), MockMarketDataProvider)
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    get_settings.cache_clear()
    provider = get_market_data_provider()
    assert isinstance(provider, AKShareProvider)
    assert AKSHARE_USAGE_BOUNDARY == provider.usage_boundary
    monkeypatch.delenv("MARKET_DATA_PROVIDER")
    get_settings.cache_clear()


def test_data_health_reflects_active_provider(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        body = client.get("/api/v1/data-health").json()
        assert body["active_provider_mode"] == "akshare"
        assert body["mock_data"] is False
        assert body["provider"]["name"] == "akshare"
        assert body["provider"]["is_mock"] is False
        assert "non-commercial" in body["provider"]["message"].lower()
        assert body["provider"]["capabilities"]["daily_bars"] is True
    finally:
        monkeypatch.delenv("MARKET_DATA_PROVIDER", raising=False)
        get_settings.cache_clear()


def test_adjust_mapping_to_akshare_params():
    captured: list[dict] = []

    def fake_hist(**kwargs):
        captured.append(kwargs)
        return list(FAKE_HIST)

    provider = offline_provider(akshare_module=fake_module(stock_zh_a_hist=fake_hist))
    for mode, expected in (("none", ""), ("qfq", "qfq"), ("hfq", "hfq")):
        bars = provider.get_daily_bars("600000", "SH", adjust=mode)
        assert bars[0].adjust_type == mode
        assert captured[-1]["adjust"] == expected
    with pytest.raises(ProviderError, match="不支持的复权口径"):
        provider.get_daily_bars("600000", "SH", adjust="invalid")


def test_min_interval_throttle():
    clock = [100.0]
    sleeps: list[float] = []

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock[0] += sec

    provider = offline_provider(
        akshare_module=fake_module(),
        min_interval_seconds=2.0,
        sleep_func=fake_sleep,
        monotonic_func=lambda: clock[0],
    )
    provider.get_daily_bars("600000", "SH", adjust="none")
    clock[0] += 0.5
    provider.get_daily_bars("600000", "SH", adjust="none")
    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(1.5)
    assert provider.diagnostics["last_wait_sec"] == pytest.approx(1.5)


def test_index_daily_bars_mapping():
    captured: list[dict] = []
    rows = [
        {
            "date": "2026-06-28",
            "open": 3400.0,
            "high": 3420.0,
            "low": 3390.0,
            "close": 3410.0,
            "volume": 100,
        },
        {
            "date": "2026-06-29",
            "open": 3410.0,
            "high": 3440.0,
            "low": 3405.0,
            "close": 3430.0,
            "volume": 120,
        },
        {
            "date": "2026-06-30",
            "open": 3430.0,
            "high": 3450.0,
            "low": 3420.0,
            "close": 3445.0,
            "volume": 130,
        },
    ]

    def fake_index(**kwargs):
        captured.append(kwargs)
        return list(rows)

    provider = offline_provider(akshare_module=fake_module(index_zh_daily_sina=fake_index))
    bars = provider.get_index_daily_bars("000001", "SH", start=date(2026, 6, 29))
    assert captured == [{"symbol": "sh000001"}]
    assert [b.trade_date for b in bars] == [date(2026, 6, 29), date(2026, 6, 30)]
    assert bars[-1].close == 3445.0
    assert bars[-1].adjust_type == "none"
    assert bars[-1].source == "akshare"
    assert bars[-1].disclosed_at.hour == 17
    assert bars[-1].is_delayed is True


def test_index_daily_bars_legacy_alias_fallback():
    captured: list[dict] = []

    def fake_legacy(**kwargs):
        captured.append(kwargs)
        return [
            {
                "date": "2026-06-30",
                "open": 3430.0,
                "high": 3450.0,
                "low": 3420.0,
                "close": 3445.0,
                "volume": 130,
            }
        ]

    provider = offline_provider(
        akshare_module=fake_module(stock_zh_index_daily=fake_legacy),
        invoker=offline_invoker(),
    )
    bars = provider.get_index_daily_bars("000001", "SH")
    assert captured == [{"symbol": "sh000001"}]
    assert len(bars) == 1
    assert bars[0].close == 3445.0


def test_index_daily_bars_missing_interface_is_clear():
    provider = offline_provider(akshare_module=fake_module(), invoker=offline_invoker())
    with pytest.raises(ProviderError, match="指数日线接口"):
        provider.get_index_daily_bars("000001", "SH")
