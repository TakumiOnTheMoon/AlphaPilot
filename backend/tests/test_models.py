from app.db import Base
from app.db.models import (
    JobRun,
    MarketBar,
    RawMarketData,
    SecurityMaster,
    TradingCalendar,
)


def test_expected_tables_registered():
    tables = set(Base.metadata.tables.keys())
    assert {
        "security_master",
        "trading_calendar",
        "raw_market_data",
        "market_bars",
        "job_runs",
    } <= tables


def test_security_id_is_primary_key():
    pk_cols = [c.name for c in SecurityMaster.__table__.primary_key.columns]
    assert pk_cols == ["security_id"]
    # stock code is not a standalone global primary key
    assert "code" not in pk_cols


def test_market_bar_unique_natural_key():
    uqs = {c.name for c in MarketBar.__table__.constraints if hasattr(c, "name")}
    assert "uq_market_bars_natural_key" in uqs


def test_job_run_unique_idempotency_key():
    uqs = {c.name for c in JobRun.__table__.constraints if hasattr(c, "name")}
    assert "uq_job_runs_idempotency_key" in uqs
    assert RawMarketData.__table__ is not None
    assert TradingCalendar.__table__ is not None


def test_market_bar_temporal_columns_present():
    cols = set(MarketBar.__table__.columns.keys())
    for c in (
        "business_time",
        "disclosed_at",
        "captured_at",
        "source",
        "source_version",
        "revision",
    ):
        assert c in cols
