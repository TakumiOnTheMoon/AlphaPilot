"""F30: multi-user settings center APIs (401, A/B isolation, blank-keeps-secret, missing key)."""

from __future__ import annotations

import os

import pytest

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
def _env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "unit-test-auth-secret-key-123456")
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "unit-test-settings-master-key")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _login(username: str, password: str):
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return client


def test_user_settings_api_isolation_and_security(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import user_settings
    from app.core.config import get_settings
    from app.main import app
    from app.services.notifications.channels import DeliveryResult
    from app.worker.create_admin import create_admin

    create_admin(username="cfg_user_a", password="Passw0rd!A")
    create_admin(username="cfg_user_b", password="Passw0rd!B")
    a = _login("cfg_user_a", "Passw0rd!A")
    b = _login("cfg_user_b", "Passw0rd!B")

    guest = TestClient(app)
    assert guest.get("/api/v1/settings/channels").status_code == 401
    assert guest.get("/api/v1/settings/overview").status_code == 401

    assert a.get("/api/v1/settings/channels").headers["cache-control"] == "no-store"
    assert len(a.get("/api/v1/settings/channels").json()["channels"]) == 7

    # Missing encryption master key -> explicit 503 (no plaintext fallback).
    monkeypatch.delenv("SETTINGS_ENCRYPTION_KEY")
    get_settings.cache_clear()
    blocked = a.put(
        "/api/v1/settings/channels/feishu",
        json={
            "enabled": True,
            "config": {"webhook_url": "https://example.invalid/hook?k=SECRET1234"},
        },
    )
    assert blocked.status_code == 503
    assert blocked.json()["detail"]["error"]["code"] == "encryption_not_configured"
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "unit-test-settings-master-key")
    get_settings.cache_clear()

    saved = a.put(
        "/api/v1/settings/channels/feishu",
        json={
            "enabled": True,
            "config": {"webhook_url": "https://example.invalid/hook?k=SECRET1234"},
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["masked_hint"].startswith("****")
    assert "SECRET1234" not in saved.text
    assert a.get("/api/v1/settings/channels").text.find("SECRET1234") == -1
    assert b.get("/api/v1/settings/channels").json()["channels"][1]["configured"] is False

    # Blank config keeps old secret.
    toggled = a.put("/api/v1/settings/channels/feishu", json={"enabled": False})
    assert toggled.status_code == 200
    assert toggled.json()["configured"] is True and toggled.json()["enabled"] is False

    monkeypatch.setattr(
        user_settings,
        "dispatch_user_notifications",
        lambda msg, configs, **kw: [DeliveryResult(channel="feishu", ok=True, status_code=200)],
    )
    a.put("/api/v1/settings/channels/feishu", json={"enabled": True})
    test = a.post("/api/v1/settings/channels/feishu/test")
    assert test.status_code == 200
    assert test.json()["channel_state"]["last_test_ok"] is True
    assert "SECRET1234" not in test.text
    assert b.post("/api/v1/settings/channels/feishu/test").status_code == 400

    # API keys isolation and no plaintext read.
    cred = a.put(
        "/api/v1/settings/api-keys/llm_assistant",
        json={
            "enabled": True,
            "provider": "openai",
            "base_url": "https://api.example.invalid/v1",
            "model_name": "gpt-test",
            "secret": "sk-abcdef9876",
        },
    )
    assert cred.status_code == 200 and "sk-abcdef9876" not in cred.text
    assert a.get("/api/v1/settings/api-keys").text.find("sk-abcdef9876") == -1
    assert b.get("/api/v1/settings/api-keys").json()["credentials"][0]["configured"] is False
    assert a.post("/api/v1/settings/api-keys/llm_assistant/test").json()["ok"] is True

    # Preferences isolation + validation + export.
    pref = a.put("/api/v1/settings/preferences/trading_defaults", json={"value": {"fee_bps": 15}})
    assert pref.status_code == 200 and pref.json()["value"]["fee_bps"] == 15
    assert (
        b.get("/api/v1/settings/preferences").json()["preferences"]["trading_defaults"]["fee_bps"]
        == 10
    )
    assert (
        a.put(
            "/api/v1/settings/preferences/trading_defaults", json={"value": {"fee_bps": 9999}}
        ).status_code
        == 422
    )
    exported = a.get("/api/v1/settings/preferences/export").text
    assert "sk-abcdef9876" not in exported and "SECRET1234" not in exported
    overview = a.get("/api/v1/settings/overview").json()
    assert (
        overview["encryption_ready"] is True
        and overview["user_id"] != b.get("/api/v1/settings/overview").json()["user_id"]
    )

    assert a.delete("/api/v1/settings/channels/feishu").json()["deleted"] is True
    assert a.delete("/api/v1/settings/api-keys/llm_assistant").json()["deleted"] is True
