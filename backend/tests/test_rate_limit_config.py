"""A04 in-process rate limiter and redacted diagnostics config tests."""

from __future__ import annotations

import os

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.rate_limit import PROTECTED_ENDPOINTS, check_rate_limit, reset_rate_limit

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


@pytest.fixture(autouse=True)
def _reset_state():
    reset_rate_limit()
    get_settings.cache_clear()
    yield
    reset_rate_limit()
    get_settings.cache_clear()


def test_rate_limiter_allow_429_retry_after_and_window_recovery(monkeypatch):
    from app.main import app

    path = "/api/v1/research/risk/stress-test/batch"
    assert path in PROTECTED_ENDPOINTS
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    get_settings.cache_clear()
    client = TestClient(app)
    payload = {"symbols": [999999]}

    # Default protected limit is 10 per 60s; first 10 pass, 11th -> 429.
    statuses = [client.post(path, json=payload).status_code for _ in range(10)]
    assert all(s == 200 for s in statuses)
    denied = client.post(path, json=payload)
    assert denied.status_code == 429
    assert denied.json()["code"] == "RATE_LIMITED"
    assert denied.json()["detail"]
    assert int(denied.headers["retry-after"]) >= 1

    # Independent endpoint isolation
    other = client.post("/api/v1/research/snapshots/batch", json={"dry_run": True})
    assert other.status_code == 200

    # Window expiry recovery via short window on direct service call
    from app.services import rate_limit

    fake_request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/custom",
            "headers": [],
            "client": ("1.2.3.4", 1234),
        }
    )
    rate_limit.reset_rate_limit()
    for _ in range(2):
        check_rate_limit(fake_request, endpoint="/custom", max_requests=2, window_seconds=0.05)
    with pytest.raises(HTTPException) as exc:
        check_rate_limit(fake_request, endpoint="/custom", max_requests=2, window_seconds=0.05)
    assert exc.value.status_code == 429
    import time

    time.sleep(0.08)
    check_rate_limit(fake_request, endpoint="/custom", max_requests=2, window_seconds=0.05)


def test_diagnostics_config_strict_whitelist_and_auth(monkeypatch):
    from app.main import app

    # Set a fake secret-like env var to assert it is never echoed.
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "super-secret-token-123")
    monkeypatch.setenv("ALERT_COOLDOWN_BACKEND", "db")
    monkeypatch.setenv("REQUEST_LOG_SLOW_MS", "800")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    get_settings.cache_clear()
    client = TestClient(app)
    resp = client.get("/api/v1/system/diagnostics/config")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    expected_keys = {
        "app_version",
        "auth_required",
        "auto_sync_enabled",
        "auto_sync_quality_audit_enabled",
        "watchlist_digest_telegram_enabled",
        "realtime_quotes_mode",
        "alert_cooldown_backend",
        "request_log_slow_ms",
        "rate_limit_enabled",
        "notify_feishu_enabled",
        "notify_dingtalk_enabled",
        "notify_wecom_enabled",
        "notify_discord_enabled",
        "notify_slack_enabled",
        "notify_webhook_enabled",
        "alert_rules_auto_dispatch_enabled",
    }
    assert set(body.keys()) == expected_keys
    assert body["alert_cooldown_backend"] == "db"
    assert body["request_log_slow_ms"] == 800
    assert body["rate_limit_enabled"] is True
    raw = resp.text.lower()
    for forbidden in (
        "secret",
        "token",
        "password",
        "dsn",
        "postgresql",
        "api_key",
        "telegram_bot_token",
    ):
        assert forbidden not in raw
    assert "super-secret-token-123" not in raw

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/system/diagnostics/config").status_code == 401
    finally:
        get_settings.cache_clear()
