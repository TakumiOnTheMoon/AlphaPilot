"""Phase U Stage 3: server-tracked auth sessions and login audit helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import AuthAuditLog, AuthSession

logger = get_logger(__name__)

AUDIT_EVENT_TYPES = frozenset(
    {
        "login_success",
        "login_failed",
        "passkey_login",
        "totp_verified",
        "logout",
        "session_revoked",
        "user_created",
        "user_updated",
    }
)
LAST_SEEN_TOUCH_SECONDS = 60


def client_ip_and_agent(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    forwarded = request.headers.get("x-forwarded-for")
    ip: str | None = None
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            ip = first[:64]
    if not ip and request.client is not None:
        ip = (request.client.host or "")[:64] or None
    ua_raw = request.headers.get("user-agent")
    user_agent = ua_raw.strip()[:512] if ua_raw and ua_raw.strip() else None
    return ip, user_agent


def simplify_user_agent(user_agent: str | None) -> str:
    """Human-readable short device/browser label (no raw UA as label)."""
    ua = (user_agent or "").lower()
    if not ua:
        return "未知设备"
    if "curl" in ua:
        browser = "curl"
    elif "python" in ua or "httpx" in ua or "testclient" in ua:
        browser = "Python/Test"
    elif "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua or "crios/" in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Browser"
    if "iphone" in ua or "ipad" in ua:
        os_name = "iOS"
    elif "android" in ua:
        os_name = "Android"
    elif "windows" in ua:
        os_name = "Windows"
    elif "mac os x" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"
    else:
        os_name = "未知系统"
    return f"{browser} · {os_name}"


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def create_auth_session(
    db: Session,
    *,
    user_id: int,
    expires_hours: float,
    request: Request | None = None,
    now: datetime | None = None,
) -> AuthSession:
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    ip, ua = client_ip_and_agent(request)
    session = AuthSession(
        user_id=user_id,
        session_id=uuid4().hex,
        ip_address=ip,
        user_agent=ua,
        created_at=moment,
        last_seen_at=moment,
        expires_at=moment + timedelta(hours=float(expires_hours)),
    )
    db.add(session)
    return session


def record_auth_audit(
    db: Session,
    event_type: str,
    *,
    user_id: int | None = None,
    request: Request | None = None,
    now: datetime | None = None,
) -> AuthAuditLog:
    if event_type not in AUDIT_EVENT_TYPES:
        raise ValueError(f"unsupported auth audit event: {event_type}")
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    ip, ua = client_ip_and_agent(request)
    row = AuthAuditLog(
        user_id=user_id,
        event_type=event_type,
        ip_address=ip,
        user_agent=ua,
        created_at=moment,
    )
    db.add(row)
    return row


def record_auth_audit_safely(
    db: Session,
    event_type: str,
    *,
    user_id: int | None = None,
    request: Request | None = None,
    now: datetime | None = None,
) -> None:
    """Best-effort failure-path audit: never turns a 401 into a 500 if DB is unavailable."""
    try:
        record_auth_audit(db, event_type, user_id=user_id, request=request, now=now)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - audit failure must not mask auth rejection
        db.rollback()
        logger.warning("auth audit write failed: %s", type(exc).__name__)


def get_session_by_sid(db: Session, session_id: str) -> AuthSession | None:
    return (
        db.execute(select(AuthSession).where(AuthSession.session_id == session_id))
        .scalars()
        .first()
    )


def validate_active_session(
    db: Session, session_id: str, *, now: datetime | None = None, touch: bool = True
) -> bool:
    """Return whether a server-tracked session exists, is unrevoked and unexpired."""
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    session = get_session_by_sid(db, session_id)
    if session is None or session.revoked_at is not None:
        return False
    expires = _as_utc(session.expires_at)
    if expires is None or expires <= moment:
        return False
    if touch:
        last_seen = _as_utc(session.last_seen_at)
        if last_seen is None or (moment - last_seen).total_seconds() >= LAST_SEEN_TOUCH_SECONDS:
            session.last_seen_at = moment
            db.commit()
    return True
