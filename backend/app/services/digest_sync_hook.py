"""A09: optional daily watchlist digest Telegram push at auto-sync end.

Only fires when ``AUTO_SYNC_ENABLED=true``, ``WATCHLIST_DIGEST_TELEGRAM_ENABLED=true`` and
``NOTIFY_TELEGRAM_ENABLED=true``. Uses the existing alert cooldown store with a calendar-day
key so at most one message is sent per natural day. All failures are logged and swallowed;
the main sync pipeline is never interrupted.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.notifications import TelegramTransport, send_telegram_text
from app.services.quote_abstractions import get_alert_cooldown_store

logger = get_logger(__name__)
DAILY_COOLDOWN_SECONDS = 24 * 60 * 60


def daily_digest_cooldown_key(now: datetime) -> str:
    return f"watchlist-digest:{now.astimezone(UTC).date().isoformat()}"


def run_post_sync_digest_hook(
    session: Session,
    *,
    now: datetime | None = None,
    transport: TelegramTransport | None = None,
) -> dict[str, Any]:
    """Send the zero-side-effect watchlist digest preview once per day (never raises)."""
    settings = get_settings()
    if not (settings.auto_sync_enabled and settings.watchlist_digest_telegram_enabled):
        return {"status": "disabled"}
    current = now or datetime.now(UTC)
    key = daily_digest_cooldown_key(current)
    store = get_alert_cooldown_store()
    try:
        if store.is_cooling_down(key, current, DAILY_COOLDOWN_SECONDS):
            return {"status": "skipped", "reason": "already_sent_today"}
        from app.api.research import build_watchlist_digest_preview_data
        from app.services.notifications.channels import NotificationMessage, dispatch_notification

        preview = build_watchlist_digest_preview_data(session)
        message = NotificationMessage(
            title="AlphaPilot 自选股每日巡检摘要",
            markdown_body=preview["markdown_summary"],
            severity="info",
            tags=["巡检"],
        )
        # Legacy injected Telegram transport preserves A09 test contract.
        if transport is not None and settings.notify_telegram_enabled:
            delivery = send_telegram_text(preview["markdown_summary"], transport=transport)
            if delivery.sent:
                store.mark(key, current)
                return {
                    "status": "sent",
                    "symbols": len(preview["symbols"]),
                    "channels": ["telegram"],
                }
            return {"status": "failed", "reason": delivery.reason or delivery.error}
        results = dispatch_notification(message)
        sent = [r.channel for r in results if r.ok]
        if sent:
            store.mark(key, current)
            return {"status": "sent", "symbols": len(preview["symbols"]), "channels": sent}
        return {"status": "failed", "reason": "no_channel_delivered"}
    except Exception as exc:  # noqa: BLE001 - hook must never block the sync pipeline
        logger.warning("post-sync watchlist digest hook failed (swallowed): %s", exc)
        return {"status": "failed", "error": str(exc)}
