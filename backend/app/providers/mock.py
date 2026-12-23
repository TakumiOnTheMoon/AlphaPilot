"""Deterministic mock provider for testing (ADR-0006).

Generates synthetic data including deliberately malformed/conflict samples
to exercise the data-quality validator. No network access, no real data.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.providers.contracts import (
    BarDTO,
    HealthStatus,
    InstrumentDTO,
    ProviderCapabilities,
)


class MockMarketDataProvider:
    name = "mock"

    capabilities = ProviderCapabilities(
        name="mock",
        markets=("CN",),
        instruments=True,
        quotes=False,
        daily_bars=True,
        intraday_bars=False,
        financials=False,
        announcements=False,
        trading_calendar=True,
        adjust_modes=("none",),
        realtime=False,
    )

    def __init__(self) -> None:
        self._instruments = [
            InstrumentDTO(code="600000", exchange="SH", name="浦发银行(MOCK)", source="mock"),
            InstrumentDTO(code="000001", exchange="SZ", name="平安银行(MOCK)", source="mock"),
        ]

    def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, message="mock provider", checked_at=datetime.now(UTC))

    def list_instruments(self) -> list[InstrumentDTO]:
        return list(self._instruments)

    def get_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
        adjust: str = "none",
    ) -> list[BarDTO]:
        start = start or date(2026, 1, 2)
        end = end or date(2026, 1, 10)
        bars: list[BarDTO] = []
        price = 10.0
        d = start
        idx = 0
        while d <= end:
            if d.weekday() < 5:  # weekdays only (synthetic)
                # Deliberately include an OHLC-invalid sample and zero-volume sample
                o = price
                c = price + (0.5 if idx % 2 == 0 else -0.3)
                h = max(o, c) + 0.2
                lo = min(o, c) - 0.2
                volume = 100000.0
                quality_flags: tuple[str, ...] = ()
                if idx == 2:
                    # OHLC violation: high < low (intentional bad sample)
                    h, lo = lo, h
                    quality_flags = ("ohlc_invalid",)
                if idx == 3:
                    volume = 0.0
                    quality_flags = ("zero_volume",)
                bars.append(
                    BarDTO(
                        code=code,
                        exchange=exchange,
                        trade_date=d,
                        open=o,
                        high=h,
                        low=lo,
                        close=c,
                        volume=volume,
                        amount=volume * c,
                        adjust_type=adjust,
                        business_time=d,
                        disclosed_at=datetime.combine(d, datetime.min.time(), tzinfo=UTC)
                        + timedelta(hours=9),
                        source="mock",
                        source_version="mock-v1",
                        revision=0,
                        quality_flags=quality_flags,
                    )
                )
                price = max(1.0, c)
            d += timedelta(days=1)
            idx += 1
        return bars

    def trading_days(self, start: date, end: date) -> set[date]:
        days: set[date] = set()
        d = start
        while d <= end:
            if d.weekday() < 5:
                days.add(d)
            d += timedelta(days=1)
        return days
