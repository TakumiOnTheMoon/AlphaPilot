"""Phase L PostgreSQL integration: controlled backfill, sync audit API & failure alerts."""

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

    def index_zh_daily_sina(**kwargs):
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
        __version__="1.20.94-test",
        stock_zh_a_hist=stock_zh_a_hist,
        index_zh_daily_sina=index_zh_daily_sina,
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


def _enable_akshare_env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "true")
    monkeypatch.setenv("AKSHARE_REQUEST_INTERVAL_SEC", "0")
    monkeypatch.setenv("AKSHARE_ADJUST", "none")
    monkeypatch.setenv("AKSHARE_SYNC_INDICES", "000001.SH")
    get_settings.cache_clear()


def test_backfill_mock_mode_and_span_validation(monkeypatch):
    from fastapi.testclient import TestClient

    import app.api.system_sync as sync_api
    from app.core.config import get_settings
    from app.main import app
    from app.providers.akshare import SHANGHAI_TZ

    client = TestClient(app)
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "mock")
    get_settings.cache_clear()
    r_mock = client.post(
        "/api/v1/system/backfill",
        json={"start_date": "2026-12-01", "end_date": "2026-12-02"},
    )
    assert r_mock.status_code == 400
    assert r_mock.json()["detail"]["error"]["code"] == "mock_mode"

    _enable_akshare_env(monkeypatch)
    monkeypatch.setattr(
        sync_api, "get_market_data_provider", lambda: _fake_provider(_fake_module())
    )
    today = datetime.now(SHANGHAI_TZ).date()
    r_span = client.post(
        "/api/v1/system/backfill",
        json={
            "start_date": (today - timedelta(days=366)).isoformat(),
            "end_date": today.isoformat(),
        },
    )
    assert r_span.status_code == 422
    assert r_span.json()["detail"]["error"]["code"] == "validation_error"
    assert "跨度" in r_span.json()["detail"]["error"]["message"]

    r_order = client.post(
        "/api/v1/system/backfill",
        json={"start_date": today.isoformat(), "end_date": (today - timedelta(days=1)).isoformat()},
    )
    assert r_order.status_code == 422


def test_backfill_success_idempotent_audit_and_pagination(monkeypatch):
    from fastapi.testclient import TestClient

    import app.api.system_sync as sync_api
    from app.db.models import LedgerTransaction, MarketBar, MarketSyncRun
    from app.db.session import session_scope
    from app.main import app
    from app.providers.akshare import SHANGHAI_TZ
    from app.worker.seed_mock import seed_mock_data

    _enable_akshare_env(monkeypatch)
    seed_mock_data()
    fake = _fake_provider(_fake_module())
    monkeypatch.setattr(sync_api, "get_market_data_provider", lambda: fake)

    client = TestClient(app)
    item = client.get("/api/v1/securities", params={"q": "600519"}).json()["items"][0]
    sid = item["security_id"]
    today = datetime.now(SHANGHAI_TZ).date()
    start_date = (today - timedelta(days=10)).isoformat()
    end_date = today.isoformat()

    with session_scope() as session:
        before_mock = session.execute(
            select(func.count(MarketBar.id)).where(
                MarketBar.security_id == sid, MarketBar.source == "mock"
            )
        ).scalar_one()
        before_ak = session.execute(
            select(func.count(MarketBar.id)).where(
                MarketBar.security_id == sid, MarketBar.source == "akshare"
            )
        ).scalar_one()
        before_ledger = session.execute(select(func.count(LedgerTransaction.id))).scalar_one()
        before_runs = session.execute(select(func.count(MarketSyncRun.id))).scalar_one()

    payload = {
        "security_codes": ["600519.SH"],
        "start_date": start_date,
        "end_date": end_date,
    }
    r1 = client.post("/api/v1/system/backfill", json=payload)
    assert r1.status_code == 200, r1.text
    body1 = r1.json()
    assert body1["sync"]["trigger"] == "backfill"
    assert body1["sync"]["status"] == "success"
    assert body1["sync"]["bars_written"] >= 1

    with session_scope() as session:
        after_ak = session.execute(
            select(func.count(MarketBar.id)).where(
                MarketBar.security_id == sid, MarketBar.source == "akshare"
            )
        ).scalar_one()
        after_mock = session.execute(
            select(func.count(MarketBar.id)).where(
                MarketBar.security_id == sid, MarketBar.source == "mock"
            )
        ).scalar_one()
        assert after_ak > before_ak
        assert after_mock == before_mock  # never overwrites Mock seeds
        assert (
            session.execute(select(func.count(LedgerTransaction.id))).scalar_one() == before_ledger
        )
        run1 = session.get(MarketSyncRun, body1["sync"]["id"])
        assert run1 is not None and run1.trigger == "backfill" and run1.status == "success"

    # Repeating the same historical range is idempotent (no duplicate akshare bars).
    r2 = client.post("/api/v1/system/backfill", json=payload)
    assert r2.status_code == 200, r2.text
    assert r2.json()["sync"]["status"] == "success"
    assert r2.json()["sync"]["bars_written"] == 0
    with session_scope() as session:
        assert (
            session.execute(
                select(func.count(MarketBar.id)).where(
                    MarketBar.security_id == sid, MarketBar.source == "akshare"
                )
            ).scalar_one()
            == after_ak
        )
        assert session.execute(select(func.count(MarketSyncRun.id))).scalar_one() >= before_runs + 2

    r_runs = client.get("/api/v1/system/sync-runs", params={"limit": 1, "offset": 0})
    assert r_runs.status_code == 200, r_runs.text
    runs_body = r_runs.json()
    assert runs_body["limit"] == 1 and runs_body["offset"] == 0
    assert runs_body["total"] >= before_runs + 2
    assert len(runs_body["items"]) == 1
    assert runs_body["items"][0]["id"] == r2.json()["sync"]["id"]
    assert runs_body["items"][0]["trigger"] == "backfill"

    r_page2 = client.get("/api/v1/system/sync-runs", params={"limit": 1, "offset": 1})
    assert r_page2.status_code == 200
    assert r_page2.json()["items"][0]["id"] == r1.json()["sync"]["id"]


def test_sync_failure_creates_in_app_alert_and_success_keeps_history(monkeypatch):
    from app.db.models import AlertEvent, MarketSyncRun
    from app.db.session import session_scope
    from app.worker.market_sync import SYNC_ALERT_RULE_NAME, run_akshare_market_sync
    from app.worker.seed_mock import seed_mock_data

    _enable_akshare_env(monkeypatch)
    seed_mock_data()
    codes = ["600519.SH", "601318.SH"]

    partial = run_akshare_market_sync(
        trigger="scheduled",
        security_codes=codes,
        provider=_fake_provider(_fake_module(fail_stock="600519")),
    )
    assert partial.status == "partial", partial
    assert partial.sync_run_id is not None
    with session_scope() as session:
        run = session.get(MarketSyncRun, partial.sync_run_id)
        assert run is not None and run.status == "partial"
        alert = session.execute(
            select(AlertEvent).where(AlertEvent.idempotency_key == f"market-sync:{run.id}:partial")
        ).scalar_one_or_none()
        assert alert is not None
        assert alert.rule_id is None and alert.is_read is False
        assert alert.rule_name == SYNC_ALERT_RULE_NAME
        assert "600519.SH" in alert.message
        assert alert.evidence_refs[0]["table"] == "market_sync_runs"
        alert_id = alert.id
        alerts_before_success = session.execute(
            select(func.count(AlertEvent.id)).where(AlertEvent.rule_name == SYNC_ALERT_RULE_NAME)
        ).scalar_one()

    recovered = run_akshare_market_sync(
        trigger="scheduled",
        security_codes=codes,
        provider=_fake_provider(_fake_module()),
    )
    assert recovered.status == "success", recovered
    with session_scope() as session:
        assert session.get(AlertEvent, alert_id) is not None
        assert (
            session.execute(
                select(func.count(AlertEvent.id)).where(
                    AlertEvent.rule_name == SYNC_ALERT_RULE_NAME
                )
            ).scalar_one()
            == alerts_before_success
        )
        run2 = session.get(MarketSyncRun, recovered.sync_run_id)
        assert run2 is not None and run2.status == "success"


def test_backfill_failure_creates_alert(monkeypatch):
    from app.db.models import AlertEvent, MarketSyncRun
    from app.db.session import session_scope
    from app.providers.akshare import SHANGHAI_TZ
    from app.worker.market_sync import run_akshare_market_sync
    from app.worker.seed_mock import seed_mock_data

    _enable_akshare_env(monkeypatch)
    seed_mock_data()
    today = datetime.now(SHANGHAI_TZ).date()
    outcome = run_akshare_market_sync(
        trigger="backfill",
        security_codes=["600519.SH"],
        start_date=today - timedelta(days=5),
        end_date=today,
        provider=_fake_provider(_fake_module(fail_stock="600519")),
    )
    assert outcome.status == "failed", outcome
    with session_scope() as session:
        run = session.get(MarketSyncRun, outcome.sync_run_id)
        assert run is not None and run.trigger == "backfill" and run.status == "failed"
        alert = session.execute(
            select(AlertEvent).where(AlertEvent.idempotency_key == f"market-sync:{run.id}:failed")
        ).scalar_one_or_none()
        assert alert is not None and alert.is_read is False
        assert "backfill" in alert.message
