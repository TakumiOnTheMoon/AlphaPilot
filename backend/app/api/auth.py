"""Phase N auth API: login / logout / me using a signed HttpOnly session cookie.

AUTH_REQUIRED defaults to false (CI/local baseline unchanged). When enabled, the
protected personal/system routes return 401 until a valid session cookie is present.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, get_db
from app.core.config import get_settings
from app.db.models import User
from app.domain.auth import MIN_SECRET_LENGTH, TokenError, sign_token, verify_password, verify_token
from app.services.auth_sessions import (
    create_auth_session,
    get_session_by_sid,
    record_auth_audit,
    record_auth_audit_safely,
)

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class AuthMeOut(BaseModel):
    auth_required: bool
    authenticated: bool
    username: str | None = None
    role: str | None = None
    user_id: int | None = None
    expires_at: datetime | None = None
    # Phase O: 2FA gate on password login
    mfa_required: bool = False
    mfa_challenge_token: str | None = None
    totp_enabled: bool = False


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def issue_session_cookie(
    response: Response,
    *,
    user_id: int,
    username: str,
    role: str,
    totp_enabled: bool = False,
    db: Session | None = None,
    request: Request | None = None,
    audit_event: str | None = "login_success",
) -> AuthMeOut:
    """Sign a session token, set the HttpOnly cookie and build the auth response.

    When `db` is supplied (Phase U), also persists an `auth_sessions` row (sid claim)
    and writes the corresponding `auth_audit_logs` event in the same commit.
    """
    settings = get_settings()
    expires_hours = float(settings.auth_token_expire_hours)
    session_id: str | None = None
    if db is not None:
        auth_session = create_auth_session(
            db, user_id=user_id, expires_hours=expires_hours, request=request
        )
        session_id = auth_session.session_id
        if audit_event:
            record_auth_audit(db, audit_event, user_id=user_id, request=request)
        db.commit()
    token = sign_token(
        user_id=user_id,
        username=username,
        role=role,
        secret=settings.auth_secret_key,
        expires_hours=expires_hours,
        purpose="session",
        session_id=session_id,
    )
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=int(expires_hours * 3600),
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
        path="/",
    )
    return AuthMeOut(
        auth_required=settings.auth_required,
        authenticated=True,
        username=username,
        role=role,
        user_id=user_id,
        expires_at=datetime.now(UTC) + timedelta(hours=expires_hours),
        totp_enabled=totp_enabled,
    )


@router.get("/auth/me", response_model=AuthMeOut)
def auth_me(user: CurrentUser = Depends(get_current_user)) -> AuthMeOut:
    """Return the current session state (never raises for guests)."""
    return AuthMeOut(
        auth_required=user.auth_required,
        authenticated=user.authenticated,
        username=user.username if user.authenticated else None,
        role=user.role if user.authenticated else None,
        user_id=user.user_id if user.authenticated else None,
    )


@router.post("/auth/login", response_model=AuthMeOut)
def auth_login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    """Verify username/password; if TOTP 2FA is enabled return a short-lived MFA challenge.

    Without 2FA the session cookie is issued directly (non-mandatory 2FA flow).
    With 2FA enabled nothing is authenticated until `POST /auth/2fa/verify-login`.
    """
    settings = get_settings()
    username = payload.username.strip()
    user = db.execute(select(User).where(User.username == username)).scalars().first()
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        record_auth_audit_safely(
            db,
            "login_failed",
            user_id=user.id if user is not None else None,
            request=request,
        )
        raise _error(401, "invalid_credentials", "用户名或密码错误")
    if len(settings.auth_secret_key or "") < MIN_SECRET_LENGTH:
        raise _error(503, "auth_not_configured", "服务端未配置 AUTH_SECRET_KEY，暂时无法登录")
    if user.totp_enabled:
        ttl_seconds = int(settings.mfa_challenge_ttl_seconds)
        challenge = sign_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
            secret=settings.auth_secret_key,
            expires_hours=ttl_seconds / 3600.0,
            purpose="mfa",
        )
        return AuthMeOut(
            auth_required=settings.auth_required,
            authenticated=False,
            mfa_required=True,
            mfa_challenge_token=challenge,
            totp_enabled=True,
        )
    return issue_session_cookie(
        response,
        user_id=user.id,
        username=user.username,
        role=user.role,
        db=db,
        request=request,
        audit_event="login_success",
    )


@router.post("/auth/logout", response_model=AuthMeOut)
def auth_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    """Revoke the current tracked session (when present), audit and clear the cookie."""
    settings = get_settings()
    token = request.cookies.get(settings.auth_cookie_name) if settings.auth_cookie_name else None
    if token and settings.auth_secret_key:
        try:
            payload = verify_token(token, secret=settings.auth_secret_key, purpose="session")
        except (TokenError, ValueError):
            payload = None
        if payload is not None:
            if payload.session_id:
                auth_session = get_session_by_sid(db, payload.session_id)
                if (
                    auth_session is not None
                    and auth_session.user_id == payload.user_id
                    and auth_session.revoked_at is None
                ):
                    auth_session.revoked_at = datetime.now(UTC)
            record_auth_audit(db, "logout", user_id=payload.user_id, request=request)
            db.commit()
    response.delete_cookie(key=settings.auth_cookie_name, path="/")
    return AuthMeOut(auth_required=settings.auth_required, authenticated=False)
