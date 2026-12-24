"""Shared FastAPI dependencies (DB session + Phase N auth context)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.domain.auth import TokenError, verify_token
from app.services.auth_sessions import validate_active_session


def get_db() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@dataclass(frozen=True)
class CurrentUser:
    """Resolved auth context for a request (guest/local when auth is disabled)."""

    user_id: int | None
    username: str
    role: str
    authenticated: bool
    auth_required: bool


def _local_context(*, auth_required: bool) -> CurrentUser:
    """Default context when AUTH_REQUIRED=false: full local single-user access."""
    return CurrentUser(
        user_id=None,
        username="local",
        role="admin",
        authenticated=False,
        auth_required=auth_required,
    )


def get_current_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """Resolve the session cookie into a CurrentUser (never raises for guests).

    Phase U: tokens carrying a `sid` must reference an unrevoked, unexpired
    `auth_sessions` row; legacy stateless tokens without `sid` remain accepted.
    """
    settings = get_settings()
    token = request.cookies.get(settings.auth_cookie_name) if settings.auth_cookie_name else None
    if token and settings.auth_secret_key:
        try:
            payload = verify_token(token, secret=settings.auth_secret_key, purpose="session")
        except (TokenError, ValueError):
            payload = None
        if payload is not None and payload.session_id:
            try:
                if not validate_active_session(db, payload.session_id):
                    payload = None
            except Exception:  # noqa: BLE001 - session lookup failure must not crash auth
                payload = None
        if payload is not None:
            return CurrentUser(
                user_id=payload.user_id,
                username=payload.username,
                role=payload.role,
                authenticated=True,
                auth_required=settings.auth_required,
            )
    return _local_context(auth_required=settings.auth_required)


def require_auth(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Gate protected routes: requires a valid session only when AUTH_REQUIRED=true."""
    settings = get_settings()
    if user.authenticated:
        return user
    if not settings.auth_required:
        return _local_context(auth_required=False)
    raise HTTPException(
        status_code=401,
        detail={"error": {"code": "unauthorized", "message": "请先登录后再操作"}},
    )


def require_authenticated_user(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Require an actually logged-in user (used by 2FA / passkey management endpoints)."""
    if not user.authenticated:
        raise HTTPException(
            status_code=401,
            detail={"error": {"code": "unauthorized", "message": "请先登录后再操作"}},
        )
    return user
