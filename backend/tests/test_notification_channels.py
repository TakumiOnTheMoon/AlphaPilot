"""A15: unified multi-channel notification adapters (100% mocked HTTP)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import asdict
from types import SimpleNamespace

import app.services.notifications as pkg
from app.services.notifications import channels


def _settings(**overrides):
    defaults: dict[str, object] = {
        "notify_telegram_enabled": True,
        "telegram_bot_token": "SECRET_BOT_TOKEN",
        "telegram_chat_id": "SECRET_CHAT",
        "notify_feishu_enabled": True,
        "feishu_webhook_url": "https://example.invalid/feishu?token=SECRET_FEISHU",
        "feishu_webhook_secret": "FEISHU_SECRET",
        "notify_dingtalk_enabled": True,
        "dingtalk_webhook_url": "https://example.invalid/dingtalk?access_token=SECRET_DING",
        "dingtalk_webhook_secret": "DINGTALK_SECRET",
        "notify_wecom_enabled": True,
        "wecom_webhook_url": "https://example.invalid/wecom?key=SECRET_WECOM",
        "notify_discord_enabled": True,
        "discord_webhook_url": "https://example.invalid/discord/SECRET_DISCORD",
        "notify_slack_enabled": True,
        "slack_webhook_url": "https://example.invalid/slack/SECRET_SLACK",
        "notify_webhook_enabled": True,
        "notify_webhook_url": "https://example.invalid/hook?key=SECRET_HOOK",
        "notify_webhook_secret": "WEBHOOK_SECRET",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_sha256_signatures():
    assert channels.feishu_sign("sec", 12345) == base64.b64encode(
        hmac.new(b"sec", b"12345\nsec", hashlib.sha256).digest()
    ).decode("ascii")
    assert channels.dingtalk_sign("sec", 12345) == channels.feishu_sign("sec", 12345)


def test_all_seven_channel_payloads_and_secret_safety(monkeypatch):
    monkeypatch.setattr(channels, "get_settings", lambda: _settings())
    captured: list[tuple[str, dict]] = []

    def transport(url: str, payload: dict, timeout_s: float) -> int:
        captured.append((url, payload))
        return 200

    # Reuse existing Telegram sender contract via monkeypatch on package module.
    monkeypatch.setattr(
        pkg,
        "send_telegram_text",
        lambda text: SimpleNamespace(sent=True, skipped=False, reason=None, error=None),
    )
    msg = channels.NotificationMessage(
        title="巡检摘要", markdown_body="- 3 条提醒", severity="info", tags=["研究"]
    )
    results = channels.dispatch_notification(msg, transport=transport)
    assert len(results) == 7
    assert all(r.ok for r in results)
    assert len(captured) == 6
    by_channel = {r.channel: r for r in results}
    assert all(r.error_code is None for r in by_channel.values())
    assert set(by_channel) == set(channels.CHANNEL_NAMES)
    assert json.dumps([asdict(r) for r in results], ensure_ascii=False).find("SECRET_") == -1

    payloads = [p for _, p in captured]
    assert any(
        p.get("msg_type") == "interactive" and "sign" in p and "timestamp" in p for p in payloads
    )
    assert any(p.get("msgtype") == "markdown" and "text" in p["markdown"] for p in payloads)
    assert any(p.get("msgtype") == "markdown" and "content" in p["markdown"] for p in payloads)
    assert any("embeds" in p for p in payloads)
    assert any(any(b.get("type") == "section" for b in p.get("blocks", [])) for p in payloads)
    assert any(p.get("severity") == "info" and p.get("tags") == ["研究"] for p in payloads)
    assert any("timestamp=" in u and "sign=" in u for u, _ in captured)


def test_disabled_channels_and_failure_isolation(monkeypatch):
    monkeypatch.setattr(channels, "get_settings", lambda: _settings())
    calls: list[str] = []

    def transport(url: str, payload: dict, timeout_s: float) -> int:
        calls.append(url)
        if "feishu" in url:
            raise TimeoutError("SECRET_URL_TIMEOUT")
        return 500

    msg = channels.NotificationMessage(title="测试", markdown_body="正文")
    results = channels.dispatch_notification(
        msg, channels=["feishu", "dingtalk", "wecom", "unknown"], transport=transport
    )
    by_channel = {r.channel: r for r in results}
    assert by_channel["feishu"].error_code == "TimeoutError"
    assert by_channel["dingtalk"].error_code == "http_500"
    assert by_channel["wecom"].error_code == "http_500"
    assert by_channel["unknown"].error_code == "unknown_channel"
    assert len(calls) == 3  # feishu failure did not block remaining channels
    assert "SECRET_" not in json.dumps([asdict(r) for r in results], ensure_ascii=False)

    monkeypatch.setattr(channels, "get_settings", lambda: _settings(notify_feishu_enabled=False))
    off = channels.dispatch_notification(msg, channels=["feishu"], transport=transport)
    assert off[0].error_code == "disabled"
    assert channels.channel_status()[0]["channel"] == "telegram"
    assert all("SECRET_" not in json.dumps(item) for item in channels.channel_status())
