"""Phase N auth API: login / logout / me using a signed HttpOnly session cookie.

AUTH_REQUIRED defaults to false (CI/local baseline unchanged). When enabled, the
protected personal/system routes return 401 until a valid session cookie is present.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, get_db
from app.core.config import get_settings
from app.db.models import User
from app.domain.auth import MIN_SECRET_LENGTH, sign_token, verify_password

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


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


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
    payload: LoginRequest, response: Response, db: Session = Depends(get_db)
) -> AuthMeOut:
    """Verify username/password and issue a signed HttpOnly session cookie."""
    settings = get_settings()
    username = payload.username.strip()
    user = db.execute(select(User).where(User.username == username)).scalars().first()
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise _error(401, "invalid_credentials", "用户名或密码错误")
    if len(settings.auth_secret_key or "") < MIN_SECRET_LENGTH:
        raise _error(503, "auth_not_configured", "服务端未配置 AUTH_SECRET_KEY，暂时无法登录")
    expires_hours = float(settings.auth_token_expire_hours)
    token = sign_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        secret=settings.auth_secret_key,
        expires_hours=expires_hours,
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
        username=user.username,
        role=user.role,
        user_id=user.id,
        expires_at=datetime.now(UTC) + timedelta(hours=expires_hours),
    )


@router.post("/auth/logout", response_model=AuthMeOut)
def auth_logout(response: Response) -> AuthMeOut:
    """Clear the session cookie (idempotent)."""
    settings = get_settings()
    response.delete_cookie(key=settings.auth_cookie_name, path="/")
    return AuthMeOut(auth_required=settings.auth_required, authenticated=False)
