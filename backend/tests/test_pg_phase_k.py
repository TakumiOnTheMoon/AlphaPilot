"""Phase K PostgreSQL integration: 0008 migration, AKShare sync job, data-source API."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        with create_engine(DATABASE_URL).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]


def _recent_dates() -> list[str]:
    from app.providers.akshare import SHANGHAI_TZ

    today = datetime.now(SHANGHAI_TZ).date()
    return [(today - timedelta(days=i)).isoformat() for i in (2, 1, 0)]


def _fake_module(fail_stock: str | None = None) -> SimpleNamespace:
    dates = _recent_dates()

    def stock_zh_a_hist(**kwargs):
        if fail_stock and kwargs.get("symbol") == fail_stock:
            raise RuntimeError("模拟上游限流")
        return [
            {
                "日期": d,
                "开盘": 10.0 + i,
                "收盘": 10.2 + i,
                "最高": 10.6 + i,
                "最低": 9.8 + i,
                "成交量": 1000 + i,
                "成交额": 10200 + i,
            }
            for i, d in enumerate(dates)
        ]

    def stock_zh_index_daily(**kwargs):
        return [
            {
                "date": d,
                "open": 3400.0 + i,
                "high": 3420.0 + i,
                "low": 3390.0 + i,
                "close": 3410.0 + i,
                "volume": 100 + i,
            }
            for i, d in enumerate(dates)
        ]

    return SimpleNamespace(
        __version__="1.14.0-test",
        stock_zh_a_hist=stock_zh_a_hist,
        stock_zh_index_daily=stock_zh_index_daily,
    )


def _fake_provider(module: SimpleNamespace):
    from app.providers.akshare import AKShareProvider
    from app.providers.governance import ProviderInvoker, RateLimiter, RetryPolicy

    return AKShareProvider(
        akshare_module=module,
        invoker=ProviderInvoker(
            timeout_seconds=2.0,
            retry=RetryPolicy(max_retries=0, backoff_base=0.0),
            rate_limiter=RateLimiter(permits_per_second=1000.0),
        ),
        min_interval_seconds=0,
    )


def test_migration_0008_roundtrip():
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0007_backtest_realism")
    assert "market_sync_runs" not in inspect(get_engine()).get_table_names()
    command.upgrade(cfg, "head")
    cols = {c["name"] for c in inspect(get_engine()).get_columns("market_sync_runs")}
    assert {
        "id",
        "provider",
        "trigger",
        "status",
        "started_at",
        "finished_at",
        "duration_ms",
        "targets_count",
        "bars_written",
        "errors",
        "job_run_id",
    } <= cols


def test_data_source_api_mock_mode_blocks_sync():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    r = client.get("/api/v1/system/data-source")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == "mock" and body["is_mock"] is True
    assert body["sync_enabled"] is False and body["last_sync"] is None
    r2 = client.post("/api/v1/system/sync-now")
    assert r2.status_code == 400
    assert r2.json()["detail"]["error"]["code"] == "mock_mode"


def _enable_akshare_env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "true")
    monkeypatch.setenv("AKSHARE_REQUEST_INTERVAL_SEC", "0")
    monkeypatch.setenv("AKSHARE_ADJUST", "none")
    monkeypatch.setenv("AKSHARE_SYNC_COOLDOWN_SEC", "60")
    monkeypatch.setenv("AKSHARE_SYNC_INDICES", "000001.SH")
    get_settings.cache_clear()


def test_akshare_sync_job_and_api_with_offline_fixture(monkeypatch):
    from fastapi.testclient import TestClient

    import app.api.system_sync as sync_api
    from app.core.config import get_settings
    from app.db.models import LedgerTransaction, MarketBar, MarketSyncRun, RawMarketData
    from app.db.session import session_scope
    from app.main import app
    from app.worker.market_sync import run_akshare_market_sync
    from app.worker.seed_mock import seed_mock_data

    _enable_akshare_env(monkeypatch)
    seed_mock_data()
    fake = _fake_provider(_fake_module())
    monkeypatch.setattr(sync_api, "get_market_data_provider", lambda: fake)

    with session_scope() as session:
        before_mocks = session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.source == "mock")
        ).scalar_one()
        before_ledger = session.execute(select(func.count(LedgerTransaction.id))).scalar_one()

    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"]
    assert items
    r_add = client.post("/api/v1/watchlists/items", json={"security_id": items[0]["security_id"]})
    assert r_add.status_code in (201, 200), r_add.text

    outcome = run_akshare_market_sync(trigger="manual", provider=fake)
    assert outcome.status == "success", outcome
    assert outcome.sync_run_id is not None

    with session_scope() as session:
        akshare_count = session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.source == "akshare")
        ).scalar_one()
        assert akshare_count >= 6
        assert (
            session.execute(
                select(func.count(RawMarketData.id)).where(RawMarketData.provider == "akshare")
            ).scalar_one()
            >= 2
        )
        assert (
            session.execute(
                select(func.count(MarketBar.id)).where(MarketBar.source == "mock")
            ).scalar_one()
            == before_mocks
        )
        assert (
            session.execute(select(func.count(LedgerTransaction.id))).scalar_one() == before_ledger
        )
        run = session.get(MarketSyncRun, outcome.sync_run_id)
        assert run is not None and run.status == "success" and run.trigger == "manual"

    ds = client.get("/api/v1/system/data-source").json()
    assert ds["provider"] == "akshare" and ds["is_mock"] is False
    assert ds["sync_enabled"] is True
    assert ds["last_sync"]["status"] == "success"

    # Immediate manual sync is blocked by cooldown (last sync happened just now).
    r_cool = client.post("/api/v1/system/sync-now")
    assert r_cool.status_code == 429
    assert r_cool.json()["detail"]["error"]["code"] == "sync_cooldown"

    # After cooldown, the API path itself performs a sync and records trigger=manual.
    monkeypatch.setenv("AKSHARE_SYNC_COOLDOWN_SEC", "0")
    get_settings.cache_clear()
    r_sync = client.post("/api/v1/system/sync-now")
    assert r_sync.status_code == 200, r_sync.text
    assert r_sync.json()["sync"]["status"] == "success"
    assert r_sync.json()["sync"]["trigger"] == "manual"


def test_akshare_sync_partial_failure_records_errors(monkeypatch):

    from app.db.models import MarketSyncRun
    from app.db.session import session_scope
    from app.worker.market_sync import run_akshare_market_sync

    _enable_akshare_env(monkeypatch)
    fake = _fake_provider(_fake_module(fail_stock="600000"))
    outcome = run_akshare_market_sync(trigger="scheduled", provider=fake)
    assert outcome.status == "partial", outcome
    assert any(e["target"] == "600000.SH" for e in outcome.errors)
    with session_scope() as session:
        run = session.get(MarketSyncRun, outcome.sync_run_id)
        assert run is not None and run.trigger == "scheduled" and run.status == "partial"
        assert len(run.errors) >= 1
