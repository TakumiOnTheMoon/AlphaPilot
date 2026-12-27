"""F23: notification channels status, test and dispatch APIs (mocked HTTP)."""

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


@pytest.mark.integration
@pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available")
def test_notifications_api_secret_free_and_dispatch(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import notifications
    from app.main import app
    from app.services.notifications.channels import DeliveryResult

    sent: list[str] = []

    def fake_dispatch(message, *, channels=None, timeout_s=5.0, transport=None):
        sent.append(message.title)
        return [
            DeliveryResult(channel=c, ok=True, status_code=200) for c in (channels or ["feishu"])
        ]

    monkeypatch.setattr(notifications, "dispatch_notification", fake_dispatch)
    monkeypatch.setenv("NOTIFY_FEISHU_ENABLED", "true")
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://example.invalid/secret-hook")
    monkeypatch.setenv("FEISHU_WEBHOOK_SECRET", "SECRET_SIGN")
    from app.core.config import get_settings

    get_settings.cache_clear()
    client = TestClient(app)

    ch = client.get("/api/v1/notifications/channels")
    assert ch.status_code == 200
    assert len(ch.json()["channels"]) == 7
    assert "SECRET_" not in ch.text
    feishu = next(c for c in ch.json()["channels"] if c["channel"] == "feishu")
    assert feishu == {"channel": "feishu", "enabled": True, "configured": True}

    diag = client.get("/api/v1/system/diagnostics/config")
    assert diag.status_code == 200
    assert diag.json()["notify_feishu_enabled"] is True
    assert "SECRET_" not in diag.text

    test = client.post("/api/v1/notifications/test", json={"channels": ["feishu"]})
    assert test.status_code == 200
    assert test.json()["results"][0]["ok"] is True
    assert "SECRET_" not in test.text

    custom = client.post(
        "/api/v1/notifications/dispatch",
        json={
            "kind": "custom",
            "title": "研究摘要",
            "markdown_body": "- 无新增风险",
            "channels": ["feishu"],
        },
    )
    assert custom.status_code == 200
    assert "研究摘要" in sent
    assert "SECRET_" not in custom.text

    missing = client.post("/api/v1/notifications/test", json={"channels": ["slack"]})
    assert missing.status_code == 400
    assert (missing.json().get("error") or missing.json()["detail"]["error"])[
        "code"
    ] == "no_configured_channels"
    get_settings.cache_clear()
