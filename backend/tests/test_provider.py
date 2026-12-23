import pytest

from app.core.errors import ProviderError, ProviderTimeoutError
from app.providers.governance import ProviderInvoker, RateLimiter, RetryPolicy
from app.providers.mock import MockMarketDataProvider


def test_mock_provider_capabilities_and_instruments():
    p = MockMarketDataProvider()
    assert p.capabilities.daily_bars is True
    assert p.capabilities.name == "mock"
    insts = p.list_instruments()
    assert len(insts) >= 18  # Phase B: 15 stocks + 3 indices
    assert {i.exchange for i in insts} == {"SH", "SZ"}


def test_mock_provider_deterministic_and_contains_anomalies():
    p = MockMarketDataProvider()
    # Anomaly samples are on 600519 (ohlc_invalid) and 000001 (zero_volume).
    bars = p.get_daily_bars("600519", "SH")
    assert len(bars) >= 120
    flagged = [b for b in bars if b.quality_flags]
    assert flagged, "mock should include deliberate anomaly samples"


def test_provider_mock_satisfies_protocol():
    from app.providers.contracts import MarketDataProvider

    assert isinstance(MockMarketDataProvider(), MarketDataProvider)


def test_invoker_retries_then_succeeds():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise ProviderError("transient")
        return "ok"

    inv = ProviderInvoker(
        retry=RetryPolicy(max_retries=3, backoff_base=0.0),
        rate_limiter=RateLimiter(permits_per_second=10000),
    )
    assert inv.invoke(flaky) == "ok"
    assert calls["n"] == 2


def test_invoker_raises_timeout_when_slow():
    inv = ProviderInvoker(
        timeout_seconds=0.01,
        retry=RetryPolicy(max_retries=0, backoff_base=0.0),
        rate_limiter=RateLimiter(permits_per_second=10000),
    )

    def slow():
        import time

        time.sleep(0.05)
        return "late"

    with pytest.raises(ProviderTimeoutError):
        inv.invoke(slow)
