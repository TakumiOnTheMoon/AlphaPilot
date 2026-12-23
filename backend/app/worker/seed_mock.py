"""Idempotent deterministic mock data seeder (Phase B demo/UI integration).

Usage: python -m app.worker.seed_mock
Writes security_master, trading_calendar, raw_market_data, market_bars.
Includes deliberate quality/conflict samples so the UI can show provenance.
No network, no real data, no AKShare. Safe to run repeatedly (idempotent).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.logging import configure_logging, get_logger
from app.db.models import MarketBar, RawMarketData, SecurityMaster, TradingCalendar
from app.db.session import session_scope
from app.domain.quality import DataQualityValidator
from app.providers.mock import MOCK_LAST_DATE, MOCK_TRADING_DAYS, MockMarketDataProvider

logger = get_logger(__name__)


def seed_mock_data() -> dict[str, int]:
    """Seed deterministic mock data. Returns counts of newly-written rows."""
    provider = MockMarketDataProvider()
    validator = DataQualityValidator()
    instruments = provider.list_instruments()
    counts = {"securities": 0, "calendar": 0, "raw": 0, "bars": 0, "conflicts": 0}

    cal_start = MOCK_LAST_DATE - timedelta(days=MOCK_TRADING_DAYS * 2)
    trading_days = provider.trading_days(cal_start, MOCK_LAST_DATE)

    with session_scope() as session:
        # ---- trading calendar (idempotent) ----
        existing_cal = {
            (r[0], r[1])
            for r in session.execute(
                select(TradingCalendar.exchange, TradingCalendar.calendar_date)
            ).all()
        }
        d = cal_start
        while d <= MOCK_LAST_DATE:
            for exchange in ("SH", "SZ"):
                if (exchange, d) in existing_cal:
                    continue
                session.add(
                    TradingCalendar(
                        exchange=exchange,
                        calendar_date=d,
                        is_trading_day=d in trading_days,
                        session_type="full_day" if d in trading_days else "closed",
                        source="mock",
                        source_version="mock-v1",
                    )
                )
                counts["calendar"] += 1
            d += timedelta(days=1)

        # ---- securities + bars ----
        for inst in instruments:
            sec = session.execute(
                select(SecurityMaster).where(
                    SecurityMaster.code == inst.code, SecurityMaster.exchange == inst.exchange
                )
            ).scalar_one_or_none()
            if sec is None:
                sec = SecurityMaster(
                    code=inst.code,
                    exchange=inst.exchange,
                    name=inst.name,
                    security_type=inst.security_type,
                    listing_status=inst.listing_status,
                    industry=inst.industry,
                    currency=inst.currency,
                    source=inst.source,
                )
                session.add(sec)
                session.flush()
                counts["securities"] += 1
            else:
                sec.industry = inst.industry

            existing_dates = {
                r[0]
                for r in session.execute(
                    select(MarketBar.trade_date).where(
                        MarketBar.security_id == sec.security_id,
                        MarketBar.adjust_type == "none",
                        MarketBar.source == (inst.source or provider.name),
                        MarketBar.revision == 0,
                    )
                ).all()
            }

            for bar in provider.get_daily_bars(inst.code, inst.exchange):
                if bar.trade_date in existing_dates:
                    continue
                qresult = validator.validate_bar(bar)
                session.add(
                    RawMarketData(
                        provider=provider.name,
                        security_id=sec.security_id,
                        raw_security_code=inst.code,
                        payload=json.dumps(
                            {
                                "code": bar.code,
                                "trade_date": bar.trade_date.isoformat(),
                                "open": bar.open,
                                "high": bar.high,
                                "low": bar.low,
                                "close": bar.close,
                                "volume": bar.volume,
                                "amount": bar.amount,
                            }
                        ),
                        source=bar.source or provider.name,
                        source_version=bar.source_version,
                        captured_at=datetime.now(UTC),
                    )
                )
                counts["raw"] += 1
                session.add(
                    MarketBar(
                        security_id=sec.security_id,
                        trade_date=bar.trade_date,
                        open=bar.open,
                        high=bar.high,
                        low=bar.low,
                        close=bar.close,
                        volume=bar.volume,
                        amount=bar.amount,
                        adjust_type=bar.adjust_type,
                        business_time=bar.business_time or bar.trade_date,
                        disclosed_at=bar.disclosed_at,
                        captured_at=datetime.now(UTC),
                        source=bar.source or provider.name,
                        source_version=bar.source_version,
                        revision=bar.revision,
                        quality_status=qresult.status,
                        is_conflict=False,
                    )
                )
                counts["bars"] += 1

        _seed_conflict_sample(session, provider, counts)

    logger.info("seed_mock_data complete: %s", counts)
    return counts


def _seed_conflict_sample(
    session, provider: MockMarketDataProvider, counts: dict[str, int]
) -> None:
    """Add one deliberate multi-source conflict row (preserved, not overwritten)."""
    sec = session.execute(
        select(SecurityMaster).where(SecurityMaster.code == "600000")
    ).scalar_one_or_none()
    if sec is None:
        return
    conflict_date = MOCK_LAST_DATE
    existing = session.execute(
        select(MarketBar).where(
            MarketBar.security_id == sec.security_id,
            MarketBar.trade_date == conflict_date,
            MarketBar.source == "mock-alt",
            MarketBar.revision == 0,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    base_bar = next(
        (b for b in provider.get_daily_bars("600000", "SH") if b.trade_date == conflict_date),
        None,
    )
    if base_bar is None:
        return
    session.add(
        MarketBar(
            security_id=sec.security_id,
            trade_date=base_bar.trade_date,
            open=base_bar.open,
            high=base_bar.high,
            low=base_bar.low,
            close=round(base_bar.close * 1.05, 4),
            volume=base_bar.volume,
            amount=base_bar.amount,
            adjust_type="none",
            business_time=base_bar.business_time or base_bar.trade_date,
            disclosed_at=base_bar.disclosed_at,
            captured_at=datetime.now(UTC),
            source="mock-alt",
            source_version="mock-v1",
            revision=0,
            quality_status="conflict",
            is_conflict=True,
        )
    )
    counts["conflicts"] += 1


if __name__ == "__main__":
    configure_logging()
    result = seed_mock_data()
    print(f"seed_mock_data complete: {result}")
