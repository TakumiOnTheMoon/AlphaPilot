"""Market data provider factory driven by MARKET_DATA_PROVIDER (ADR-0006 / Phase F)."""

from __future__ import annotations

from app.core.config import get_settings
from app.providers.contracts import MarketDataProvider
from app.providers.mock import MockMarketDataProvider


def get_market_data_provider() -> MarketDataProvider:
    """Return the configured provider; default is always offline deterministic Mock."""
    settings = get_settings()
    if settings.is_mock_provider:
        return MockMarketDataProvider()
    from app.providers.akshare import AKShareProvider

    return AKShareProvider()
