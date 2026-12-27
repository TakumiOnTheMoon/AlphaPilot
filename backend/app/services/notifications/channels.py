"""A15: unified multi-channel notification adapters (stdlib HTTP only).

All channel switches are off by default. URLs, tokens and secrets are never logged or
returned in API responses. Any channel failure/timeout is isolated from other channels.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_BODY_CHARS = 3500
HttpTransport = Callable[[str, Mapping[str, Any], float], int]


class NotificationChannel(StrEnum):
    TELEGRAM = "telegram"
    FEISHU = "feishu"
    DINGTALK = "dingtalk"
    WECOM = "wecom"
    DISCORD = "discord"
    SLACK = "slack"
    WEBHOOK = "webhook"


CHANNEL_NAMES: tuple[str, ...] = tuple(c.value for c in NotificationChannel)


@dataclass(frozen=True)
class NotificationMessage:
    title: str
    markdown_body: str
    severity: str = "info"
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DeliveryResult:
    channel: str
    ok: bool
    status_code: int | None = None
    error_code: str | None = None
    duration_ms: int = 0


def _default_http_post(url: str, payload: Mapping[str, Any], timeout_s: float) -> int:
    body = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        return int(response.status)


def _format_body(message: NotificationMessage) -> str:
    head = f"**{message.title}**\n\n" if message.title else ""
    tags = " ".join(f"#{t}" for t in message.tags[:6])
    tail = f"\n\n{tags}" if tags else ""
    return (head + message.markdown_body + tail)[:MAX_BODY_CHARS]


def channel_status() -> list[dict[str, Any]]:
    """Secret-free status for all 7 channels (never returns URL/token/secret)."""
    s = get_settings()
    return [
        {
            "channel": "telegram",
            "enabled": bool(s.notify_telegram_enabled),
            "configured": bool(s.telegram_bot_token.strip() and s.telegram_chat_id.strip()),
        },
        {
            "channel": "feishu",
            "enabled": bool(s.notify_feishu_enabled),
            "configured": bool(s.feishu_webhook_url.strip()),
        },
        {
            "channel": "dingtalk",
            "enabled": bool(s.notify_dingtalk_enabled),
            "configured": bool(s.dingtalk_webhook_url.strip()),
        },
        {
            "channel": "wecom",
            "enabled": bool(s.notify_wecom_enabled),
            "configured": bool(s.wecom_webhook_url.strip()),
        },
        {
            "channel": "discord",
            "enabled": bool(s.notify_discord_enabled),
            "configured": bool(s.discord_webhook_url.strip()),
        },
        {
            "channel": "slack",
            "enabled": bool(s.notify_slack_enabled),
            "configured": bool(s.slack_webhook_url.strip()),
        },
        {
            "channel": "webhook",
            "enabled": bool(s.notify_webhook_enabled),
            "configured": bool(s.notify_webhook_url.strip()),
        },
    ]


def feishu_sign(secret: str, timestamp: int) -> str:
    """Feishu custom bot HMAC-SHA256 signature (timestamp + newline + secret)."""
    string = f"{timestamp}\n{secret}".encode()
    return base64.b64encode(
        hmac.new(secret.encode("utf-8"), string, hashlib.sha256).digest()
    ).decode("ascii")


def dingtalk_sign(secret: str, timestamp: int) -> str:
    """DingTalk custom bot HMAC-SHA256 signature."""
    string = f"{timestamp}\n{secret}".encode()
    return base64.b64encode(
        hmac.new(secret.encode("utf-8"), string, hashlib.sha256).digest()
    ).decode("ascii")


def _build_payload(
    channel: str,
    message: NotificationMessage,
    settings: Any,
    timestamp: int,
) -> tuple[str, dict[str, Any], str]:
    """Return (url, payload, hmac_secret) for a channel; never log the result."""
    body = _format_body(message)
    title = message.title[:120]
    if channel == "feishu":
        payload: dict[str, Any] = {
            "msg_type": "interactive",
            "card": {
                "header": {"title": {"tag": "plain_text", "content": title}},
                "elements": [{"tag": "markdown", "content": body}],
            },
        }
        secret = settings.feishu_webhook_secret.strip()
        if secret:
            payload["timestamp"] = timestamp
            payload["sign"] = feishu_sign(secret, timestamp)
        return settings.feishu_webhook_url.strip(), payload, ""
    if channel == "dingtalk":
        payload = {"msgtype": "markdown", "markdown": {"title": title, "text": body}}
        secret = settings.dingtalk_webhook_secret.strip()
        url = settings.dingtalk_webhook_url.strip()
        if secret:
            qs = urllib.parse.urlencode(
                {"timestamp": timestamp, "sign": dingtalk_sign(secret, timestamp)}
            )
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}{qs}"
        return url, payload, ""
    if channel == "wecom":
        return (
            settings.wecom_webhook_url.strip(),
            {"msgtype": "markdown", "markdown": {"content": body[:4096]}},
            "",
        )
    if channel == "discord":
        return (
            settings.discord_webhook_url.strip(),
            {
                "content": title[:2000],
                "embeds": [{"title": title[:256], "description": body[:4096]}],
            },
            "",
        )
    if channel == "slack":
        return (
            settings.slack_webhook_url.strip(),
            {
                "text": title,
                "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": body[:3000]}}],
            },
            "",
        )
    if channel == "webhook":
        payload = {
            "title": title,
            "body": body,
            "severity": message.severity,
            "tags": message.tags[:6],
            "timestamp": timestamp,
        }
        secret = settings.notify_webhook_secret.strip()
        return settings.notify_webhook_url.strip(), payload, secret
    raise ValueError(f"unsupported_channel: {channel}")


def _send_telegram_channel(message: NotificationMessage, timeout_s: float) -> DeliveryResult:
    """Reuse existing Phase U Telegram sender without duplicating transport logic."""
    from app.services.notifications import send_telegram_text

    delivery = send_telegram_text(f"{message.title}\n\n{message.markdown_body}"[:4000])
    return DeliveryResult(
        channel="telegram",
        ok=delivery.sent,
        status_code=200 if delivery.sent else None,
        error_code=None
        if delivery.sent
        else (delivery.reason or delivery.error or "delivery_failed"),
    )


def dispatch_notification(
    message: NotificationMessage,
    *,
    channels: Sequence[str] | None = None,
    timeout_s: float = 5.0,
    transport: HttpTransport | None = None,
) -> list[DeliveryResult]:
    """Dispatch to enabled+configured channels; isolate failures and never leak secrets."""
    settings = get_settings()
    targets = list(channels) if channels else list(CHANNEL_NAMES)
    results: list[DeliveryResult] = []
    timestamp = int(time.time())
    for channel in targets:
        started = time.monotonic()
        if channel not in CHANNEL_NAMES:
            results.append(DeliveryResult(channel=channel, ok=False, error_code="unknown_channel"))
            continue
        status = next(item for item in channel_status() if item["channel"] == channel)
        if not status["enabled"]:
            results.append(DeliveryResult(channel=channel, ok=False, error_code="disabled"))
            continue
        if not status["configured"]:
            results.append(DeliveryResult(channel=channel, ok=False, error_code="not_configured"))
            continue
        try:
            if channel == "telegram":
                result = _send_telegram_channel(message, timeout_s)
            else:
                url, payload, sign_secret = _build_payload(channel, message, settings, timestamp)
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                if sign_secret:
                    headers["X-AlphaPilot-Signature"] = (
                        "sha256="
                        + hmac.new(sign_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                    )
                if transport is not None:
                    code = transport(url, payload, timeout_s)
                else:
                    req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                        code = int(resp.status)
                result = DeliveryResult(
                    channel=channel,
                    ok=200 <= code < 300,
                    status_code=code,
                    error_code=None if 200 <= code < 300 else f"http_{code}",
                )
        except Exception as exc:  # noqa: BLE001 - isolate every channel failure
            logger.warning(
                "notification delivery failed for channel=%s: %s", channel, type(exc).__name__
            )
            result = DeliveryResult(channel=channel, ok=False, error_code=type(exc).__name__)
        results.append(
            DeliveryResult(
                channel=result.channel,
                ok=result.ok,
                status_code=result.status_code,
                error_code=result.error_code,
                duration_ms=max(0, int((time.monotonic() - started) * 1000)),
            )
        )
    return results
