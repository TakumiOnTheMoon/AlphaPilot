"""MarketDataProvider protocol and supporting types (ADR-0006).

Independent of any single vendor. Capabilities, health, timeout, retry,
rate-limit, coverage, quality, source priority and provenance are modeled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderCapabilities:
    name: str
    markets: tuple[str, ...] = ("CN",)
    instruments: bool = True
    quotes: bool = False
    daily_bars: bool = True
    intraday_bars: bool = False
    financials: bool = False
    announcements: bool = False
    trading_calendar: bool = True
    adjust_modes: tuple[str, ...] = ("none",)
    realtime: bool = False


@dataclass(frozen=True)
class HealthStatus:
    healthy: bool
    message: str = ""
    checked_at: datetime | None = None


@dataclass(frozen=True)
class InstrumentDTO:
    code: str
    exchange: str
    name: str
    security_type: str = "stock"
    listing_status: str = "listed"
    listing_date: date | None = None
    delisting_date: date | None = None
    currency: str = "CNY"
    source: str | None = None
    industry: str | None = None


@dataclass(frozen=True)
class BarDTO:
    code: str
    exchange: str
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    adjust_type: str = "none"
    business_time: date | None = None
    disclosed_at: datetime | None = None
    source: str | None = None
    source_version: str | None = None
    revision: int = 0
    is_delayed: bool = False
    quality_flags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ProviderDiagnostics:
    last_error: str | None = None
    calls: int = 0
    failures: int = 0


@runtime_checkable
class MarketDataProvider(Protocol):
    """Vendor-independent market data provider contract."""

    capabilities: ProviderCapabilities

    def health_check(self) -> HealthStatus: ...

    def list_instruments(self) -> list[InstrumentDTO]: ...

    def get_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
        adjust: str = "none",
    ) -> list[BarDTO]: ...

    def trading_days(self, start: date, end: date) -> set[date]: ...
