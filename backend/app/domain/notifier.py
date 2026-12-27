"""v0.23.0: user-isolated notification dispatcher (pure config -> payload, injectable HTTP).

When ``channel_configs`` is None, delegates to the legacy `.env` dispatcher unchanged.
When provided, builds payloads strictly from the per-user decrypted configs and never falls
back to administrator global `.env` secrets. All failures are isolated per channel.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Mapping, Sequence
from types import SimpleNamespace
from typing import Any

from app.core.logging import get_logger
from app.services.notifications import _default_http_post as _telegram_http_post
from app.services.notifications.channels import (
    CHANNEL_NAMES,
    DeliveryResult,
    NotificationMessage,
    _build_payload,
    dispatch_notification,
)

logger = get_logger(__name__)
UserTransport = Any


def _user_settings_view(channel_configs: Mapping[str, Mapping[str, Any]]) -> Any:
    """Build an isolated settings-like object containing only this user's channel values."""

    def val(channel: str, key: str) -> str:
        cfg = channel_configs.get(channel) or {}
        raw = cfg.get(key)
        return str(raw).strip() if raw is not None else ""

    return SimpleNamespace(
        telegram_bot_token=val("telegram", "bot_token"),
        telegram_chat_id=val("telegram", "chat_id"),
        feishu_webhook_url=val("feishu", "webhook_url"),
        feishu_webhook_secret=val("feishu", "secret"),
        dingtalk_webhook_url=val("dingtalk", "webhook_url"),
        dingtalk_webhook_secret=val("dingtalk", "secret"),
        wecom_webhook_url=val("wecom", "webhook_url"),
        discord_webhook_url=val("discord", "webhook_url"),
        slack_webhook_url=val("slack", "webhook_url"),
        notify_webhook_url=val("webhook", "webhook_url"),
        notify_webhook_secret=val("webhook", "secret"),
    )


def _telegram_user_post(
    token: str, chat_id: str, text: str, transport: UserTransport | None, timeout_s: float
) -> Any:
    if transport is not None:
        return transport(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": chat_id, "text": text[:3900]},
            timeout_s,
        )
    return _telegram_http_post(token, chat_id, text)


def dispatch_user_notifications(
    message: NotificationMessage,
    channel_configs: Mapping[str, Mapping[str, Any]] | None,
    *,
    channels: Sequence[str] | None = None,
    timeout_s: float = 5.0,
    transport: UserTransport | None = None,
) -> list[DeliveryResult]:
    """Deliver to enabled channels from user-level configs; never touches global .env secrets."""
    if channel_configs is None:
        return dispatch_notification(
            message, channels=channels, timeout_s=timeout_s, transport=transport
        )
    targets = [c for c in (channels or list(CHANNEL_NAMES)) if c in CHANNEL_NAMES]
    settings = _user_settings_view(channel_configs)
    results: list[DeliveryResult] = []
    for channel in targets:
        cfg = channel_configs.get(channel) or {}
        if not cfg:
            results.append(DeliveryResult(channel=channel, ok=False, error_code="not_configured"))
            continue
        try:
            if channel == "telegram":
                token = str(cfg.get("bot_token") or "").strip()
                chat_id = str(cfg.get("chat_id") or "").strip()
                if not token or not chat_id:
                    results.append(
                        DeliveryResult(channel=channel, ok=False, error_code="not_configured")
                    )
                    continue
                body = f"{message.title}\n\n{message.markdown_body}"[:4000]
                res = _telegram_user_post(token, chat_id, body, transport, timeout_s)
                ok = True if not isinstance(res, Mapping) or res.get("ok") is not False else False
                results.append(
                    DeliveryResult(
                        channel=channel,
                        ok=ok,
                        status_code=200 if ok else None,
                        error_code=None if ok else "delivery_failed",
                    )
                )
                continue
            url, payload, sign_secret = _build_payload(channel, message, settings, 0)
            if not url:
                results.append(
                    DeliveryResult(channel=channel, ok=False, error_code="not_configured")
                )
                continue
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            if transport is not None:
                code = transport(url, payload, timeout_s)
            else:
                import hashlib
                import hmac

                headers = {"Content-Type": "application/json"}
                if sign_secret:
                    headers["X-AlphaPilot-Signature"] = (
                        "sha256="
                        + hmac.new(sign_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                    )
                req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    code = int(resp.status)
            ok = 200 <= code < 300
            results.append(
                DeliveryResult(
                    channel=channel,
                    ok=ok,
                    status_code=code,
                    error_code=None if ok else f"http_{code}",
                )
            )
        except Exception as exc:  # noqa: BLE001 - isolate channel failures
            logger.warning(
                "user notification delivery failed for channel=%s: %s", channel, type(exc).__name__
            )
            results.append(DeliveryResult(channel=channel, ok=False, error_code=type(exc).__name__))
    return results
