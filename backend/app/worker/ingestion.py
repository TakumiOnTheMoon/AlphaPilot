"""Mock-provider ingestion workflow (Phase A; no real provider)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import MarketBar, RawMarketData, SecurityMaster
from app.db.session import session_scope
from app.domain.quality import DataQualityValidator
from app.providers.mock import MockMarketDataProvider
from app.worker.runner import JobResult, run_job

logger = get_logger(__name__)


def run_mock_ingestion(idempotency_key: str) -> JobResult:
    """Ingest mock bars: persist raw + normalized with quality status."""
    provider = MockMarketDataProvider()
    validator = DataQualityValidator()

    def operation(job_run_id: int) -> int:
        instruments = provider.list_instruments()
        written = 0
        with session_scope() as session:
            for inst in instruments:
                sec = session.execute(
                    select(SecurityMaster).where(
                        SecurityMaster.code == inst.code,
                        SecurityMaster.exchange == inst.exchange,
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
                        listing_date=inst.listing_date,
                        delisting_date=inst.delisting_date,
                        currency=inst.currency,
                        source=inst.source,
                    )
                    session.add(sec)
                    session.flush()
                else:
                    sec.industry = inst.industry
                # Idempotency: skip bars already present for this natural key.
                existing_dates = {
                    row[0]
                    for row in session.execute(
                        select(MarketBar.trade_date).where(
                            MarketBar.security_id == sec.security_id,
                            MarketBar.adjust_type == "none",
                            MarketBar.source == (inst.source or provider.name),
                            MarketBar.revision == 0,
                        )
                    ).all()
                }
                bars = provider.get_daily_bars(inst.code, inst.exchange)
                for bar in bars:
                    if bar.trade_date in existing_dates:
                        continue
                    # Raw layer (preserve original payload)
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
                            ingestion_run_id=job_run_id,
                        )
                    )
                    qresult = validator.validate_bar(bar)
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
                            ingestion_run_id=job_run_id,
                        )
                    )
                    written += 1
        return written

    return run_job(
        "mock_ingestion",
        idempotency_key,
        operation,
        timeout_seconds=60.0,
        max_attempts=2,
    )
