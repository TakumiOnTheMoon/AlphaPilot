"""Phase N PostgreSQL integration: opt-in BaoStock fallback in the market sync job."""

from __future__ import annotations

import os
from datetime import datetime, time, timedelta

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


def _enable_fallback_env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "true")
    monkeypatch.setenv("AKSHARE_REQUEST_INTERVAL_SEC", "0")
    monkeypatch.setenv("AKSHARE_ADJUST", "none")
    monkeypatch.setenv("AKSHARE_SYNC_COOLDOWN_SEC", "0")
    monkeypatch.setenv("AKSHARE_SYNC_INDICES", "000001.SH")
    monkeypatch.setenv("MARKET_DATA_FALLBACK_PROVIDER", "baostock")
    get_settings.cache_clear()


class _FakePrimary:
    """Fails for 600000 (simulated upstream error) and returns empty for others."""

    def get_daily_bars(self, code, exchange, start=None, end=None, adjust="none"):
        if code == "600000":
            raise RuntimeError("模拟主源限流")
        return []

    def get_index_daily_bars(self, code, exchange, start=None, end=None):
        return []


def _recent_bar(code: str, exchange: str, adjust: str, offset: int):
    from app.providers.akshare import SHANGHAI_TZ
    from app.providers.contracts import BarDTO

    day = datetime.now(SHANGHAI_TZ).date() - timedelta(days=offset)
    return BarDTO(
        code=code,
        exchange=exchange,
        trade_date=day,
        open=10.0,
        high=10.6,
        low=9.9,
        close=10.2,
        volume=1000.0,
        amount=10200.0,
        adjust_type=adjust,
        business_time=day,
        disclosed_at=datetime.combine(day, time(17, 0), tzinfo=SHANGHAI_TZ),
        source="baostock",
        source_version="0.8.9-test",
        revision=0,
        is_delayed=True,
    )


class _FakeFallback:
    """Offline BaoStock-like fallback returning deterministic recent bars."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def get_daily_bars(self, code, exchange, start=None, end=None, adjust="none"):
        self.calls.append((code, exchange))
        return [_recent_bar(code, exchange, adjust, offset) for offset in (2, 1)]

    def get_index_daily_bars(self, code, exchange, start=None, end=None):
        return []


class _FailingFallback:
    def get_daily_bars(self, code, exchange, start=None, end=None, adjust="none"):
        raise RuntimeError("备源也失败")

    def get_index_daily_bars(self, code, exchange, start=None, end=None):
        return []


def _add_watchlist_600000(client) -> None:
    items = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"]
    assert items
    r_add = client.post("/api/v1/watchlists/items", json={"security_id": items[0]["security_id"]})
    assert r_add.status_code in (200, 201), r_add.text


def test_baostock_fallback_fills_after_primary_failure(monkeypatch):
    from fastapi.testclient import TestClient

    import app.worker.market_sync as market_sync
    from app.db.models import MarketBar, MarketSyncRun
    from app.db.session import session_scope
    from app.main import app
    from app.worker.market_sync import run_akshare_market_sync
    from app.worker.seed_mock import seed_mock_data

    _enable_fallback_env(monkeypatch)
    seed_mock_data()
    fallback = _FakeFallback()
    monkeypatch.setattr(market_sync, "_make_fallback_provider", lambda: fallback)

    client = TestClient(app)
    _add_watchlist_600000(client)

    with session_scope() as session:
        before_mock = session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.source == "mock")
        ).scalar_one()

    outcome = run_akshare_market_sync(trigger="manual", provider=_FakePrimary())
    assert outcome.status == "success", outcome
    assert outcome.errors == []
    assert any(code == "600000" for code, _ in fallback.calls)

    with session_scope() as session:
        baostock_bars = session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.source == "baostock")
        ).scalar_one()
        assert baostock_bars >= 2
        after_mock = session.execute(
            select(func.count(MarketBar.id)).where(MarketBar.source == "mock")
        ).scalar_one()
        assert after_mock == before_mock  # never overwrites Mock facts
        run = session.get(MarketSyncRun, outcome.sync_run_id)
        assert run is not None and run.status == "success" and run.trigger == "manual"


def test_baostock_fallback_failure_records_combined_error(monkeypatch):
    from fastapi.testclient import TestClient

    import app.worker.market_sync as market_sync
    from app.main import app
    from app.worker.market_sync import run_akshare_market_sync
    from app.worker.seed_mock import seed_mock_data

    _enable_fallback_env(monkeypatch)
    seed_mock_data()
    monkeypatch.setattr(market_sync, "_make_fallback_provider", lambda: _FailingFallback())

    client = TestClient(app)
    _add_watchlist_600000(client)

    outcome = run_akshare_market_sync(trigger="manual", provider=_FakePrimary())
    assert outcome.status in {"partial", "failed"}
    errs = [e for e in outcome.errors if e["target"] == "600000.SH"]
    assert errs
    assert "主源失败" in errs[0]["error"]
    assert "baostock" in errs[0]["error"]


def test_portfolio_backtest_api_equal_weight():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [it["security_id"] for it in items[:2]]
    assert len(ids) == 2

    r = client.post(
        "/api/v1/backtest/portfolio-run",
        json={
            "security_ids": ids,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["symbols"]) == 2
    assert sum(s["weight_pct"] for s in body["symbols"]) == pytest.approx(100.0)
    assert body["equity_curve"]
    assert body["metrics"]["total_return_pct"] is not None
    assert body["notice"]

    # A single security is rejected by schema validation (min_length=2).
    r_bad = client.post(
        "/api/v1/backtest/portfolio-run",
        json={"security_ids": ids[:1], "strategy": "MA_CROSS"},
    )
    assert r_bad.status_code == 422


def test_auth_gating_and_login_logout_flow(monkeypatch):
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app
    from app.worker.create_admin import create_admin
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    username = f"admin-{uuid4().hex[:8]}"
    password = "test-password-123"
    user_id, created = create_admin(username=username, password=password)
    assert created is True
    user_id2, created2 = create_admin(username=username, password=password)
    assert created2 is False
    assert user_id2 == user_id

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "pg-test-secret-key-1234567890")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        # Protected endpoint is 401 before login; public read endpoints stay open.
        r_before = client.get("/api/v1/accounts")
        assert r_before.status_code == 401, r_before.text
        assert r_before.json()["detail"]["error"]["code"] == "unauthorized"
        # Phase U: all business routes are gated when AUTH_REQUIRED=true.
        assert client.get("/api/v1/market/overview").status_code == 401

        # Wrong password rejected.
        r_bad = client.post(
            "/api/v1/auth/login", json={"username": username, "password": "wrong-password"}
        )
        assert r_bad.status_code == 401
        assert r_bad.json()["detail"]["error"]["code"] == "invalid_credentials"

        # Login succeeds and issues an HttpOnly SameSite=Lax cookie.
        r_login = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        )
        assert r_login.status_code == 200, r_login.text
        assert r_login.json()["authenticated"] is True
        set_cookie = r_login.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie

        # Protected endpoint now allowed; /auth/me reports the session.
        assert client.get("/api/v1/accounts").status_code == 200
        me = client.get("/api/v1/auth/me").json()
        assert me["authenticated"] is True
        assert me["username"] == username

        # Logout clears the cookie -> protected endpoint is 401 again.
        r_out = client.post("/api/v1/auth/logout")
        assert r_out.status_code == 200
        assert client.get("/api/v1/accounts").status_code == 401
    finally:
        monkeypatch.delenv("AUTH_REQUIRED", raising=False)
        monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
        get_settings.cache_clear()
