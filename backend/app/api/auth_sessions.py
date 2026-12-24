"""Phase U Stage 3: active session management and login audit log API."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_authenticated_user
from app.core.config import get_settings
from app.db.models import AuthAuditLog, AuthSession
from app.domain.auth import TokenError, verify_token
from app.services.auth_sessions import (
    get_session_by_sid,
    record_auth_audit,
    simplify_user_agent,
)

router = APIRouter(tags=["auth"])


class SessionOut(BaseModel):
    id: int
    ip_address: str | None = None
    user_agent: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool = False


class SessionListResponse(BaseModel):
    items: list[SessionOut] = Field(default_factory=list)
    total: int = 0
    current_session_id: int | None = None


class RevokeSessionResponse(BaseModel):
    revoked: bool
    id: int
    current: bool = False


class RevokeOthersResponse(BaseModel):
    revoked_count: int
    current_session_id: int | None = None


class AuthAuditLogOut(BaseModel):
    id: int
    event_type: str
    ip_address: str | None = None
    user_agent: str
    created_at: datetime


class AuthAuditLogListResponse(BaseModel):
    items: list[AuthAuditLogOut] = Field(default_factory=list)
    total: int = 0
    limit: int = 30


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _current_sid(request: Request) -> str | None:
    settings = get_settings()
    if not settings.auth_cookie_name or not settings.auth_secret_key:
        return None
    token = request.cookies.get(settings.auth_cookie_name)
    if not token:
        return None
    try:
        payload = verify_token(token, secret=settings.auth_secret_key, purpose="session")
    except (TokenError, ValueError):
        return None
    return payload.session_id


def _current_session_row(db: Session, request: Request, user_id: int | None) -> AuthSession | None:
    sid = _current_sid(request)
    if not sid or user_id is None:
        return None
    row = get_session_by_sid(db, sid)
    if row is None or row.user_id != user_id or row.revoked_at is not None:
        return None
    return row


def _session_out(row: AuthSession, current_id: int | None) -> SessionOut:
    return SessionOut(
        id=row.id,
        ip_address=row.ip_address,
        user_agent=simplify_user_agent(row.user_agent),
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        expires_at=row.expires_at,
        is_current=current_id is not None and row.id == current_id,
    )


def _audit_out(row: AuthAuditLog) -> AuthAuditLogOut:
    return AuthAuditLogOut(
        id=row.id,
        event_type=row.event_type,
        ip_address=row.ip_address,
        user_agent=simplify_user_agent(row.user_agent),
        created_at=row.created_at,
    )


@router.get("/auth/sessions", response_model=SessionListResponse)
def list_auth_sessions(
    request: Request,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> SessionListResponse:
    """List active (unrevoked, unexpired) sessions for the current user."""
    now = datetime.now(UTC)
    current = _current_session_row(db, request, user.user_id)
    rows = (
        db.execute(
            select(AuthSession)
            .where(
                AuthSession.user_id == user.user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.last_seen_at.desc(), AuthSession.id.desc())
        )
        .scalars()
        .all()
    )
    current_id = current.id if current is not None else None
    return SessionListResponse(
        items=[_session_out(row, current_id) for row in rows],
        total=len(rows),
        current_session_id=current_id,
    )


@router.delete("/auth/sessions/{session_id}", response_model=RevokeSessionResponse)
def revoke_auth_session(
    session_id: int,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> RevokeSessionResponse:
    """Revoke one session owned by the current user."""
    row = db.get(AuthSession, session_id)
    if row is None or row.user_id != user.user_id:
        raise _error(404, "not_found", f"session {session_id} not found")
    current = _current_session_row(db, request, user.user_id)
    is_current = current is not None and current.id == row.id
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        record_auth_audit(db, "session_revoked", user_id=user.user_id, request=request)
        db.commit()
    if is_current:
        settings = get_settings()
        response.delete_cookie(key=settings.auth_cookie_name, path="/")
    return RevokeSessionResponse(revoked=True, id=row.id, current=is_current)


@router.post("/auth/sessions/revoke-others", response_model=RevokeOthersResponse)
def revoke_other_auth_sessions(
    request: Request,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> RevokeOthersResponse:
    """Revoke every other active session for the current user, keeping this device."""
    now = datetime.now(UTC)
    current = _current_session_row(db, request, user.user_id)
    stmt = select(AuthSession).where(
        AuthSession.user_id == user.user_id,
        AuthSession.revoked_at.is_(None),
    )
    if current is not None:
        stmt = stmt.where(AuthSession.id != current.id)
    rows = db.execute(stmt).scalars().all()
    revoked = 0
    for row in rows:
        row.revoked_at = now
        revoked += 1
    if revoked:
        record_auth_audit(db, "session_revoked", user_id=user.user_id, request=request)
        db.commit()
    return RevokeOthersResponse(
        revoked_count=revoked,
        current_session_id=current.id if current is not None else None,
    )


@router.get("/auth/audit-logs", response_model=AuthAuditLogListResponse)
def list_auth_audit_logs(
    limit: int = Query(default=30, ge=1, le=100),
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> AuthAuditLogListResponse:
    """Recent login/session audit events for the current user (newest first)."""
    rows = (
        db.execute(
            select(AuthAuditLog)
            .where(AuthAuditLog.user_id == user.user_id)
            .order_by(AuthAuditLog.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return AuthAuditLogListResponse(
        items=[_audit_out(row) for row in rows], total=len(rows), limit=limit
    )
