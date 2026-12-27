"""Phase U Stage 2: lightweight Telegram notification service (stdlib only, injected transport).

Default disabled (`NOTIFY_TELEGRAM_ENABLED=false`) so local/CI runs never touch the network.
All failures are swallowed by caller-facing helpers so notifications never break sync or
quote ingestion. Never logs token/chat id values.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.notifications.channels import CHANNEL_NAMES as CHANNEL_NAMES
from app.services.notifications.channels import DeliveryResult as DeliveryResult
from app.services.notifications.channels import NotificationChannel as NotificationChannel
from app.services.notifications.channels import NotificationMessage as NotificationMessage
from app.services.notifications.channels import channel_status as channel_status
from app.services.notifications.channels import dingtalk_sign as dingtalk_sign
from app.services.notifications.channels import dispatch_notification as dispatch_notification
from app.services.notifications.channels import feishu_sign as feishu_sign

logger = get_logger(__name__)

TelegramTransport = Callable[[str, str, str], Any]
TELEGRAM_API_BASE = "https://api.telegram.org"
TELEGRAM_TIMEOUT_SECONDS = 5.0

_ALERT_COOLDOWN_LOCK = threading.Lock()
_ALERT_COOLDOWN_LAST: dict[str, datetime] = {}


@dataclass(frozen=True)
class NotificationDelivery:
    sent: bool
    skipped: bool = False
    reason: str | None = None
    error: str | None = None


def reset_alert_notification_cooldown() -> None:
    with _ALERT_COOLDOWN_LOCK:
        _ALERT_COOLDOWN_LAST.clear()


def notification_status() -> dict[str, Any]:
    """Secret-free status for diagnostics/UI (never returns token or chat id)."""
    settings = get_settings()
    token_configured = bool((settings.telegram_bot_token or "").strip())
    chat_configured = bool((settings.telegram_chat_id or "").strip())
    if not settings.notify_telegram_enabled:
        state = "disabled"
    elif token_configured and chat_configured:
        state = "ready"
    else:
        state = "incomplete"
    return {
        "enabled": bool(settings.notify_telegram_enabled),
        "state": state,
        "telegram_configured": token_configured and chat_configured,
        "token_configured": token_configured,
        "chat_id_configured": chat_configured,
        "alert_cooldown_minutes": int(settings.alert_notify_cooldown_minutes),
        "channel": "telegram",
    }


def _default_http_post(token: str, chat_id: str, text: str) -> Any:
    """Minimal stdlib Telegram Bot API sendMessage (only called when enabled + configured)."""
    url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    body = json.dumps(
        {"chat_id": chat_id, "text": text[:3900], "disable_web_page_preview": True},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=TELEGRAM_TIMEOUT_SECONDS) as response:
        raw = response.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw)
    except ValueError:
        return {"ok": True}


def send_telegram_text(
    text: str, *, transport: TelegramTransport | None = None
) -> NotificationDelivery:
    """Deliver one message. Never raises; returns structured delivery status."""
    settings = get_settings()
    if not settings.notify_telegram_enabled:
        return NotificationDelivery(sent=False, skipped=True, reason="disabled")
    token = (settings.telegram_bot_token or "").strip()
    chat_id = (settings.telegram_chat_id or "").strip()
    if not token or not chat_id:
        return NotificationDelivery(sent=False, skipped=True, reason="not_configured")
    sender = transport or _default_http_post
    try:
        result = sender(token, chat_id, text[:4000])
        if isinstance(result, Mapping) and result.get("ok") is False:
            return NotificationDelivery(
                sent=False, error=str(result.get("description") or "telegram rejected")
            )
        return NotificationDelivery(sent=True)
    except Exception as exc:  # noqa: BLE001 - notification failure must not break host flow
        logger.warning("telegram notification failed: %s", type(exc).__name__)
        return NotificationDelivery(sent=False, error=f"{type(exc).__name__}: {exc}")


def _run_value(run: Any, key: str, default: Any = None) -> Any:
    if isinstance(run, Mapping):
        return run.get(key, default)
    return getattr(run, key, default)


def format_sync_summary(run: Any) -> str:
    status = str(_run_value(run, "status", "unknown"))
    trigger = str(_run_value(run, "trigger_type", "manual"))
    added = int(_run_value(run, "records_added", 0) or 0)
    updated = int(_run_value(run, "records_updated", 0) or 0)
    duration = _run_value(run, "duration_ms")
    error = _run_value(run, "error_message")
    lines = [
        f"AlphaPilot 盘后同步：{status}",
        f"触发：{trigger} · 新增 {added} · 更新 {updated}"
        + (f" · 耗时 {duration}ms" if duration is not None else ""),
    ]
    if error:
        lines.append(f"错误：{str(error)[:300]}")
    lines.append("仅研究辅助，不构成投资建议。")
    return "\n".join(lines)


def notify_sync_result(
    run: Any, *, transport: TelegramTransport | None = None
) -> NotificationDelivery:
    """Send pipeline completion/failure summary (no-op unless enabled)."""
    if not get_settings().notify_telegram_enabled:
        return NotificationDelivery(sent=False, skipped=True, reason="disabled")
    try:
        return send_telegram_text(format_sync_summary(run), transport=transport)
    except Exception as exc:  # noqa: BLE001
        logger.warning("sync notification skipped: %s", type(exc).__name__)
        return NotificationDelivery(sent=False, error=str(exc))


def _quote_field(quote: Any, key: str, default: Any = None) -> Any:
    if isinstance(quote, Mapping):
        return quote.get(key, default)
    return getattr(quote, key, default)


def format_alert_message(rule: Any, quote: Any) -> str:
    rule_name = str(_run_value(rule, "name", "告警规则"))
    symbol = str(_quote_field(quote, "symbol", "?"))
    price = _quote_field(quote, "price")
    change_pct = _quote_field(quote, "change_pct")
    source = _quote_field(quote, "source", "realtime")
    price_text = f"{float(price):.2f}" if price is not None else "--"
    change_text = f"{float(change_pct):+.2f}%" if change_pct is not None else "--"
    return (
        f"AlphaPilot 实时告警 · {rule_name}\n"
        f"{symbol} 现价 {price_text}（{change_text}，来源 {source}）\n"
        "仅研究辅助，不构成投资建议。"
    )


def notify_alert_triggered(
    rule: Any,
    quote: Any,
    *,
    now: datetime | None = None,
    transport: TelegramTransport | None = None,
) -> NotificationDelivery:
    """Push a triggered realtime quote alert; per rule+symbol cooldown dedupes bursts."""
    settings = get_settings()
    if not settings.notify_telegram_enabled:
        return NotificationDelivery(sent=False, skipped=True, reason="disabled")
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    rule_id = _run_value(rule, "id", None)
    symbol = _quote_field(quote, "symbol", "?")
    cooldown_key = f"rule:{rule_id}:{symbol}"
    cooldown_minutes = max(0, int(settings.alert_notify_cooldown_minutes))
    with _ALERT_COOLDOWN_LOCK:
        last = _ALERT_COOLDOWN_LAST.get(cooldown_key)
        if (
            last is not None
            and cooldown_minutes > 0
            and (moment - last).total_seconds() < cooldown_minutes * 60
        ):
            return NotificationDelivery(sent=False, skipped=True, reason="cooldown")
        _ALERT_COOLDOWN_LAST[cooldown_key] = moment
    try:
        return send_telegram_text(format_alert_message(rule, quote), transport=transport)
    except Exception as exc:  # noqa: BLE001
        logger.warning("alert notification skipped: %s", type(exc).__name__)
        return NotificationDelivery(sent=False, error=str(exc))


def send_test_notification(*, transport: TelegramTransport | None = None) -> NotificationDelivery:
    return send_telegram_text(
        "AlphaPilot 测试通知：Telegram 通知通道配置有效。仅研究辅助，不构成投资建议。",
        transport=transport,
    )
