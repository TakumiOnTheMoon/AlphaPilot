"""Deterministic mock provider for testing and Phase B demo data (ADR-0006).

Generates synthetic data including deliberately malformed samples to exercise
the data-quality validator. No network access, no real data.
All values are DETERMINISTIC (seeded by code) so tests and UI are repeatable.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

from app.providers.contracts import (
    BarDTO,
    HealthStatus,
    InstrumentDTO,
    ProviderCapabilities,
)

# Fixed anchor: the mock market data ends on this date (deterministic).
MOCK_LAST_DATE = date(2026, 6, 30)
MOCK_TRADING_DAYS = 130  # business days

# 15 stocks across industries + 3 indices (synthetic; clearly fictional names).
_STOCKS: list[tuple[str, str, str, str, float]] = [
    ("600000", "SH", "浦发银行(MOCK)", "银行", 10.0),
    ("600519", "SH", "贵州茅台(MOCK)", "白酒", 1680.0),
    ("601318", "SH", "中国平安(MOCK)", "保险", 45.0),
    ("600036", "SH", "招商银行(MOCK)", "银行", 35.0),
    ("601899", "SH", "紫金矿业(MOCK)", "有色金属", 17.0),
    ("600900", "SH", "长江电力(MOCK)", "电力", 28.0),
    ("601012", "SH", "隆基绿能(MOCK)", "光伏", 19.0),
    ("600030", "SH", "中信证券(MOCK)", "证券", 22.0),
    ("000001", "SZ", "平安银行(MOCK)", "银行", 11.0),
    ("000858", "SZ", "五粮液(MOCK)", "白酒", 140.0),
    ("002594", "SZ", "比亚迪(MOCK)", "汽车", 250.0),
    ("000333", "SZ", "美的集团(MOCK)", "家用电器", 65.0),
    ("300750", "SZ", "宁德时代(MOCK)", "电池", 190.0),
    ("002415", "SZ", "海康威视(MOCK)", "电子", 30.0),
    ("300059", "SZ", "东方财富(MOCK)", "证券", 15.0),
]

_INDICES: list[tuple[str, str, str, str, float]] = [
    ("000001", "SH", "上证指数(MOCK)", "指数", 3100.0),
    ("399001", "SZ", "深证成指(MOCK)", "指数", 9800.0),
    ("399006", "SZ", "创业板指(MOCK)", "指数", 1900.0),
]


def _mock_price_curve(seed: float, n: int) -> list[float]:
    """Deterministic, mildly trending/oscillating price curve."""
    out: list[float] = []
    for i in range(n):
        drift = 1.0 + 0.0006 * i
        wave = 1.0 + 0.08 * math.sin(i / 9.0 + seed)
        jitter = 0.02 * math.sin(i * 1.7 + seed * 3.1)
        out.append(round(max(0.5, seed * drift * wave * (1.0 + jitter)), 4))
    return out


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
        self._instruments: list[InstrumentDTO] = []
        self._bases: dict[str, float] = {}
        for code, ex, name, industry, base in _STOCKS:
            self._instruments.append(
                InstrumentDTO(
                    code=code,
                    exchange=ex,
                    name=name,
                    security_type="stock",
                    listing_status="listed",
                    source="mock",
                    industry=industry,
                )
            )
            self._bases[code] = base
        for code, ex, name, industry, base in _INDICES:
            self._instruments.append(
                InstrumentDTO(
                    code=code,
                    exchange=ex,
                    name=name,
                    security_type="index",
                    listing_status="listed",
                    source="mock",
                    industry=industry,
                )
            )
            self._bases[code] = base

    def health_check(self) -> HealthStatus:
        return HealthStatus(
            healthy=True,
            message="mock provider (deterministic demo data)",
            checked_at=datetime.now(UTC),
        )

    def list_instruments(self) -> list[InstrumentDTO]:
        return list(self._instruments)

    def trading_days(self, start: date, end: date) -> set[date]:
        days: set[date] = set()
        d = start
        while d <= end:
            if d.weekday() < 5:
                days.add(d)
            d += timedelta(days=1)
        return days

    def _all_days(self) -> list[date]:
        all_days: list[date] = []
        d = MOCK_LAST_DATE
        while len(all_days) < MOCK_TRADING_DAYS:
            if d.weekday() < 5:
                all_days.append(d)
            d -= timedelta(days=1)
        all_days.reverse()
        return all_days

    def get_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
        adjust: str = "none",
    ) -> list[BarDTO]:
        base = self._bases.get(code)
        if base is None:
            return []
        all_days = self._all_days()
        closes = _mock_price_curve(base, len(all_days))
        bars: list[BarDTO] = []
        for idx, (day, close) in enumerate(zip(all_days, closes, strict=True)):
            if start is not None and day < start:
                continue
            if end is not None and day > end:
                continue
            prev = closes[idx - 1] if idx > 0 else close
            o = round(prev, 4)
            c = round(close, 4)
            h = round(max(o, c) * 1.02, 4)
            lo = round(min(o, c) * 0.98, 4)
            volume = float(1_000_000 + (idx % 7) * 100_000)
            flags: tuple[str, ...] = ()
            if code == "600519" and idx == len(all_days) - 5:
                h, lo = lo, h
                flags = ("ohlc_invalid",)
            if code == "000001" and idx == len(all_days) - 4:
                volume = 0.0
                flags = ("zero_volume",)
            bars.append(
                BarDTO(
                    code=code,
                    exchange=exchange,
                    trade_date=day,
                    open=o,
                    high=h,
                    low=lo,
                    close=c,
                    volume=volume,
                    amount=round(volume * c, 2),
                    adjust_type=adjust,
                    business_time=day,
                    disclosed_at=datetime(day.year, day.month, day.day, 9, 0, tzinfo=UTC),
                    source="mock",
                    source_version="mock-v1",
                    revision=0,
                    quality_flags=flags,
                )
            )
        return bars

    def get_simulated_quotes(
        self, symbols: list[str] | None = None, *, timestamp: str | None = None
    ) -> list[dict[str, object]]:
        """Deterministic in-memory quote snapshots for tests/demo (Phase T; zero network)."""
        from app.services.quote_sources import canonical_symbol

        ts = timestamp or "2026-06-30T15:00:00+08:00"
        by_symbol: dict[str, InstrumentDTO] = {
            f"{inst.code}.{inst.exchange}": inst for inst in self._instruments
        }
        targets = [canonical_symbol(s) for s in symbols] if symbols else sorted(by_symbol.keys())
        out: list[dict[str, object]] = []
        for idx, symbol in enumerate(targets):
            inst = by_symbol.get(symbol)
            code, _, exchange = symbol.partition(".")
            base = self._bases.get(code)
            if base is None:
                continue
            wave = math.sin((idx + 1) * 1.37)
            price = round(max(0.01, base * (1.0 + 0.002 * wave)), 2)
            change = round(0.15 * wave, 2)
            out.append(
                {
                    "symbol": symbol,
                    "code": code,
                    "exchange": exchange,
                    "name": inst.name if inst else None,
                    "price": price,
                    "change_pct": change,
                    "volume": float(1_000_000 + (idx % 5) * 100_000),
                    "timestamp": ts,
                    "source": "mock",
                }
            )
        return out
