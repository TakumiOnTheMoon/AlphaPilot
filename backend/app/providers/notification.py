"""Notification abstraction (Phase E / docs/notification-design.md).

Default channels: in-app (DB-persisted `alert_events`) + console/log adapter.
No SMTP, Telegram, Webhook tokens or external pushes are configured or hardcoded (R5).
Notifications are observational only — they never trigger trading or ledger writes (R1).
"""

from __future__ import annotations

from typing import Protocol

from app.core.logging import get_logger
from app.domain.alerts import AlertCandidate

logger = get_logger(__name__)


class NotificationProvider(Protocol):
    channel: str

    def send(self, candidate: AlertCandidate) -> str: ...


class InAppNotificationProvider:
    """In-app channel: audit log adapter; actual persistence happens in `alert_events`."""

    channel = "in_app"

    def send(self, candidate: AlertCandidate) -> str:
        logger.info(
            "in_app_notification queued rule=%s key=%s message=%s",
            candidate.rule_id,
            candidate.idempotency_key,
            candidate.message,
        )
        return "in_app_persisted"


class ConsoleNotificationProvider:
    """Console/log adapter for local development; no external side effects."""

    channel = "console"

    def send(self, candidate: AlertCandidate) -> str:
        logger.info(
            "[ALERT][%s] %s | %s", candidate.rule_name, candidate.message, candidate.idempotency_key
        )
        return "console_logged"


DEFAULT_PROVIDERS: tuple[NotificationProvider, ...] = (
    InAppNotificationProvider(),
    ConsoleNotificationProvider(),
)


def dispatch_notification(candidate: AlertCandidate) -> str:
    """Deliver to local safe channels only; return aggregate delivery status."""
    statuses = [p.send(candidate) for p in DEFAULT_PROVIDERS]
    return ",".join(statuses)
