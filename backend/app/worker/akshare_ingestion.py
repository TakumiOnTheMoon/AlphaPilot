"""Opt-in AKShare ingestion workflow (Phase F; personal research / non-commercial only).

Maps AKShare bars to `raw_market_data` + `market_bars` with ADR-0004 temporal semantics
and ADR-0005 provenance. Never overwrites existing Mock/other-source records: conflicts are
marked via `is_conflict`. Network failures are contained as structured JobResult failures.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import MarketBar, RawMarketData, SecurityMaster
from app.db.session import session_scope
from app.domain.quality import DataQualityValidator
from app.providers.akshare import AKShareProvider
from app.providers.contracts import BarDTO
from app.worker.runner import JobResult, run_job

logger = get_logger(__name__)


def filter_quality_bars(bars: Sequence[BarDTO]) -> tuple[list[BarDTO], list[BarDTO]]:
    """Return (accepted, rejected) using the existing DataQualityValidator."""
    validator = DataQualityValidator()
    accepted: list[BarDTO] = []
    rejected: list[BarDTO] = []
    for bar in bars:
        result = validator.validate_bar(bar)
        (accepted if result.is_ok else rejected).append(bar)
    return accepted, rejected


def _persist_bars(
    session,
    sec: SecurityMaster,
    code: str,
    bars: Sequence[BarDTO],
    run_id: int,
    *,
    source: str = "akshare",
) -> int:
    written = 0
    for bar in bars:
        captured = datetime.now(UTC)
        existing_raw = session.execute(
            select(RawMarketData.id).where(
                RawMarketData.provider == source,
                RawMarketData.security_id == sec.security_id,
                RawMarketData.raw_security_code == code,
                RawMarketData.source == source,
            )
        ).first()
        if existing_raw is None:
            session.add(
                RawMarketData(
                    provider=source,
                    security_id=sec.security_id,
                    raw_security_code=code,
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
                    source=source,
                    source_version=bar.source_version,
                    captured_at=captured,
                    ingestion_run_id=run_id,
                )
            )
        same = session.execute(
            select(MarketBar.id).where(
                MarketBar.security_id == sec.security_id,
                MarketBar.trade_date == bar.trade_date,
                MarketBar.adjust_type == bar.adjust_type,
                MarketBar.source == source,
                MarketBar.revision == bar.revision,
            )
        ).first()
        if same is not None:
            continue
        others = (
            session.execute(
                select(MarketBar).where(
                    MarketBar.security_id == sec.security_id,
                    MarketBar.trade_date == bar.trade_date,
                    MarketBar.adjust_type == bar.adjust_type,
                    MarketBar.source != source,
                )
            )
            .scalars()
            .all()
        )
        # Multi-source conflict: flag both sides, never overwrite existing facts.
        for other in others:
            other.is_conflict = True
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
                captured_at=captured,
                source=source,
                source_version=bar.source_version,
                revision=bar.revision,
                quality_status=DataQualityValidator().validate_bar(bar).status,
                is_conflict=bool(others),
                ingestion_run_id=run_id,
            )
        )
        written += 1
    return written


# Public aliases: default source is "akshare" (Phase K), generic `persist_source_bars`
# lets the Phase N fallback provider persist with its own `source` (e.g. "baostock").
persist_akshare_bars = _persist_bars
persist_source_bars = _persist_bars


def run_akshare_ingestion(
    *,
    idempotency_key: str | None = None,
    codes: Sequence[tuple[str, str]] | None = None,
    provider: AKShareProvider | None = None,
) -> JobResult:
    """Run a single opt-in AKShare ingestion; safe to call from CLI, never by CI."""
    active_provider = provider or AKShareProvider()
    key = idempotency_key or f"akshare-ingestion:{uuid4().hex}"

    def operation(run_id: int) -> int:
        written = 0
        with session_scope() as session:
            targets = codes
            if targets is None:
                securities = (
                    session.execute(
                        select(SecurityMaster).where(SecurityMaster.security_type == "stock")
                    )
                    .scalars()
                    .all()
                )
                targets = [(s.code, s.exchange) for s in securities]
            for code, exchange in targets:
                sec = session.execute(
                    select(SecurityMaster).where(
                        SecurityMaster.code == code, SecurityMaster.exchange == exchange
                    )
                ).scalar_one_or_none()
                if sec is None:
                    logger.info("akshare skip unknown security %s.%s", code, exchange)
                    continue
                bars = active_provider.get_daily_bars(code, exchange, adjust="none")
                accepted, rejected = filter_quality_bars(bars)
                if rejected:
                    logger.warning("akshare quality filtered %d bars for %s", len(rejected), code)
                written += _persist_bars(session, sec, code, accepted, run_id)
        return written

    return run_job("akshare_ingestion", key, operation, timeout_seconds=120.0, max_attempts=1)


def main() -> None:
    """Local personal-research sandbox entrypoint (requires explicit opt-in install)."""
    print(run_akshare_ingestion())


if __name__ == "__main__":
    main()
