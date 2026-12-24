"""Phase U Stage 2: DB-free Telegram notification and realtime alert-rule tests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.services import notifications
from app.services.realtime_quotes import LatestQuote, _quote_alert_message


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for key in (
        "NOTIFY_TELEGRAM_ENABLED",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "ALERT_NOTIFY_COOLDOWN_MINUTES",
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    notifications.reset_alert_notification_cooldown()
    yield
    get_settings.cache_clear()
    notifications.reset_alert_notification_cooldown()


def test_phase_u_notification_defaults_and_secret_free_status(monkeypatch):
    settings = get_settings()
    assert settings.notify_telegram_enabled is False
    assert settings.telegram_bot_token == ""
    assert settings.telegram_chat_id == ""
    assert settings.alert_notify_cooldown_minutes == 30

    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "super-secret-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "998877")
    get_settings.cache_clear()
    status = notifications.notification_status()
    assert status["enabled"] is True
    assert status["state"] == "ready"
    assert status["telegram_configured"] is True
    serialized = str(status)
    assert "super-secret-token" not in serialized
    assert "998877" not in serialized

    monkeypatch.setenv("TELEGRAM_CHAT_ID", "")
    get_settings.cache_clear()
    assert notifications.notification_status()["state"] == "incomplete"


def test_delivery_disabled_and_injected_transport_swallows_failure(monkeypatch):
    calls: list[tuple[str, str, str]] = []

    def ok_transport(token: str, chat: str, text: str) -> dict:
        calls.append((token, chat, text))
        return {"ok": True}

    delivery = notifications.send_telegram_text("hello", transport=ok_transport)
    assert delivery.skipped and delivery.reason == "disabled"
    assert calls == []

    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "chat-456")
    get_settings.cache_clear()
    sent = notifications.send_telegram_text("hello", transport=ok_transport)
    assert sent.sent is True
    assert calls == [("token-123", "chat-456", "hello")]

    def broken(token: str, chat: str, text: str) -> dict:
        raise RuntimeError("network down")

    failed = notifications.send_telegram_text("hello", transport=broken)
    assert failed.sent is False and "network down" in (failed.error or "")


def test_sync_summary_and_alert_cooldown(monkeypatch):
    text = notifications.format_sync_summary(
        {
            "status": "failed",
            "trigger_type": "scheduled",
            "records_added": 3,
            "records_updated": 1,
            "duration_ms": 120,
            "error_message": "boom",
        }
    )
    assert "failed" in text and "boom" in text and "新增 3" in text
    assert "不构成投资建议" in text

    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "chat-456")
    get_settings.cache_clear()
    calls: list[str] = []

    def transport(_token: str, _chat: str, body: str) -> dict:
        calls.append(body)
        return {"ok": True}

    @dataclass
    class Rule:
        id: int = 7
        name: str = "价格上限"

    quote = {"symbol": "600000.SH", "price": 12.5, "change_pct": 3.2, "source": "tencent"}
    now = datetime(2026, 12, 24, 2, 0, tzinfo=UTC)
    first = notifications.notify_alert_triggered(Rule(), quote, now=now, transport=transport)
    second = notifications.notify_alert_triggered(
        Rule(), quote, now=now + timedelta(minutes=5), transport=transport
    )
    third = notifications.notify_alert_triggered(
        Rule(), quote, now=now + timedelta(minutes=31), transport=transport
    )
    assert first.sent is True
    assert second.skipped and second.reason == "cooldown"
    assert third.sent is True
    assert len(calls) == 2
    assert "600000.SH" in calls[0]


def test_realtime_price_alert_message_conditions():
    quote = LatestQuote(
        symbol="600000.SH",
        code="600000",
        exchange="SH",
        price=10.5,
        change_pct=2.5,
        volume=100,
        timestamp="2026-12-24T10:00:00+08:00",
        source="tencent",
    )
    assert _quote_alert_message("PRICE_ABOVE", {"threshold": 10.0}, quote)
    assert _quote_alert_message("PRICE_ABOVE", {"threshold": 11.0}, quote) is None
    assert _quote_alert_message("PRICE_BELOW", {"threshold": 11.0}, quote)
    assert _quote_alert_message("PCT_CHANGE_ABOVE", {"threshold_pct": 2.0}, quote)
    assert _quote_alert_message("PCT_CHANGE_ABOVE", {"threshold_pct": 5.0}, quote) is None


def test_notification_status_and_test_api(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    status = client.get("/api/v1/system/notification-status")
    assert status.status_code == 200, status.text
    assert status.json()["enabled"] is False
    assert "token" not in status.json() or status.json()["token_configured"] is False

    disabled = client.post("/api/v1/system/notification-test")
    assert disabled.status_code == 400
    assert disabled.json()["detail"]["error"]["code"] == "notification_disabled"

    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    get_settings.cache_clear()
    incomplete = client.post("/api/v1/system/notification-test")
    assert incomplete.status_code == 503
    assert incomplete.json()["detail"]["error"]["code"] == "notification_not_configured"

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "chat-456")
    get_settings.cache_clear()
    called: list[str] = []

    def fake_send(**_kwargs) -> notifications.NotificationDelivery:
        called.append("sent")
        return notifications.NotificationDelivery(sent=True)

    monkeypatch.setattr(notifications, "send_test_notification", fake_send)
    ok = client.post("/api/v1/system/notification-test")
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"sent": True, "message": "测试通知已发送"}
    assert called == ["sent"]
