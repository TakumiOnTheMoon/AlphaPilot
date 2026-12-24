"""Phase O: non-mandatory TOTP 2FA management + two-step login verification.

Users without 2FA log in with a single password step (unchanged). When 2FA is enabled
`POST /auth/login` returns a short-lived `mfa_challenge_token` (5 min) instead of a
session cookie; `POST /auth/2fa/verify-login` accepts a 6-digit TOTP code or a one-time
recovery code and only then issues the real session cookie.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.auth import AuthMeOut, issue_session_cookie
from app.api.deps import CurrentUser, get_db, require_authenticated_user
from app.core.config import get_settings
from app.db.models import User
from app.domain.auth import MIN_SECRET_LENGTH, TokenError, verify_password, verify_token
from app.domain.totp import (
    RECOVERY_CODE_COUNT,
    TotpSecretError,
    build_otpauth_uri,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_codes,
    verify_and_consume_recovery_code,
    verify_totp,
)
from app.services.auth_sessions import record_auth_audit_safely

router = APIRouter(tags=["auth"])


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class TotpDisableIn(BaseModel):
    password: str | None = Field(default=None, max_length=256)
    code: str | None = Field(default=None, max_length=64)


class TotpStatusOut(BaseModel):
    totp_enabled: bool
    recovery_codes_remaining: int


class TotpSetupOut(BaseModel):
    totp_enabled: bool
    secret: str
    otpauth_uri: str
    issuer: str
    account: str


class TotpEnableOut(BaseModel):
    totp_enabled: bool
    recovery_codes: list[str]
    recovery_codes_count: int = RECOVERY_CODE_COUNT


class TotpDisableOut(BaseModel):
    totp_enabled: bool


class VerifyLoginRequest(BaseModel):
    mfa_challenge_token: str = Field(min_length=1, max_length=4096)
    code: str = Field(min_length=1, max_length=64)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _require_secret() -> str:
    settings = get_settings()
    if len(settings.auth_secret_key or "") < MIN_SECRET_LENGTH:
        raise _error(503, "auth_not_configured", "服务端未配置 AUTH_SECRET_KEY，暂时无法使用 2FA")
    return settings.auth_secret_key


def _current_db_user(db: Session, user: CurrentUser) -> User:
    if user.user_id is None:
        raise _error(401, "unauthorized", "请先登录后再操作")
    db_user = db.get(User, user.user_id)
    if db_user is None or not db_user.is_active:
        raise _error(401, "unauthorized", "用户不存在或已停用")
    return db_user


@router.get("/auth/2fa/status", response_model=TotpStatusOut)
def totp_status(
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> TotpStatusOut:
    db_user = _current_db_user(db, user)
    hashes = list(db_user.recovery_codes_hashes or [])
    return TotpStatusOut(
        totp_enabled=bool(db_user.totp_enabled),
        recovery_codes_remaining=len(hashes) if db_user.totp_enabled else 0,
    )


@router.post("/auth/2fa/setup", response_model=TotpSetupOut)
def totp_setup(
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> TotpSetupOut:
    """Generate a pending TOTP secret + otpauth URI (not yet enabled)."""
    secret_key = _require_secret()
    db_user = _current_db_user(db, user)
    if db_user.totp_enabled:
        raise _error(409, "totp_already_enabled", "已开启两步验证，如需更换请先关闭")
    secret = generate_totp_secret()
    db_user.totp_secret_encrypted = encrypt_totp_secret(secret, secret=secret_key)
    db_user.totp_verified_at = None
    db.commit()
    issuer = get_settings().totp_issuer
    return TotpSetupOut(
        totp_enabled=False,
        secret=secret,
        otpauth_uri=build_otpauth_uri(secret, account=db_user.username, issuer=issuer),
        issuer=issuer,
        account=db_user.username,
    )


@router.post("/auth/2fa/enable", response_model=TotpEnableOut)
def totp_enable(
    payload: TotpCodeIn,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> TotpEnableOut:
    """Confirm the first 6-digit code, enable 2FA and return the 8 recovery codes once."""
    secret_key = _require_secret()
    db_user = _current_db_user(db, user)
    if db_user.totp_enabled:
        raise _error(409, "totp_already_enabled", "两步验证已开启")
    if not db_user.totp_secret_encrypted:
        raise _error(400, "totp_setup_required", "请先调用 /auth/2fa/setup 获取密钥")
    try:
        secret = decrypt_totp_secret(db_user.totp_secret_encrypted, secret=secret_key)
    except TotpSecretError as exc:
        raise _error(500, "totp_secret_invalid", "TOTP 密钥无法解密，请重新 setup") from exc
    if not verify_totp(secret, payload.code):
        raise _error(400, "invalid_totp", "动态码校验失败，请检查时间同步后重试")
    codes = generate_recovery_codes()
    db_user.recovery_codes_hashes = hash_recovery_codes(codes)
    db_user.totp_enabled = True
    db_user.totp_verified_at = datetime.now(UTC)
    db.commit()
    return TotpEnableOut(totp_enabled=True, recovery_codes=codes)


@router.post("/auth/2fa/disable", response_model=TotpDisableOut)
def totp_disable(
    payload: TotpDisableIn,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> TotpDisableOut:
    """Disable 2FA after re-verifying the current password or a valid TOTP code."""
    db_user = _current_db_user(db, user)
    if not db_user.totp_enabled:
        return TotpDisableOut(totp_enabled=False)
    verified = False
    if payload.password and verify_password(payload.password, db_user.password_hash):
        verified = True
    elif payload.code:
        try:
            secret = decrypt_totp_secret(
                db_user.totp_secret_encrypted or "", secret=_require_secret()
            )
        except TotpSecretError:
            secret = ""
        if secret and verify_totp(secret, payload.code):
            verified = True
    if not verified:
        raise _error(400, "invalid_verification", "请提供当前密码或有效的 6 位动态码")
    db_user.totp_enabled = False
    db_user.totp_secret_encrypted = None
    db_user.totp_verified_at = None
    db_user.recovery_codes_hashes = []
    db.commit()
    return TotpDisableOut(totp_enabled=False)


@router.post("/auth/2fa/verify-login", response_model=AuthMeOut)
def verify_login_2fa(
    payload: VerifyLoginRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    """Second login step: TOTP code or one-time recovery code -> session cookie."""
    secret_key = _require_secret()
    try:
        token = verify_token(payload.mfa_challenge_token, secret=secret_key, purpose="mfa")
    except (TokenError, ValueError) as exc:
        record_auth_audit_safely(db, "login_failed", request=request)
        raise _error(401, "invalid_mfa_challenge", "两步验证挑战已失效，请重新登录") from exc
    db_user = db.get(User, token.user_id)
    if db_user is None or not db_user.is_active:
        raise _error(401, "unauthorized", "用户不存在或已停用")
    if not db_user.totp_enabled:
        raise _error(400, "totp_not_enabled", "该账号未开启两步验证")
    code_text = (payload.code or "").strip().replace(" ", "")
    verified = False
    if code_text.isdigit() and len(code_text) == 6:
        try:
            secret = decrypt_totp_secret(db_user.totp_secret_encrypted or "", secret=secret_key)
        except TotpSecretError:
            secret = ""
        if secret and verify_totp(secret, code_text):
            verified = True
    else:
        matched, remaining = verify_and_consume_recovery_code(
            code_text, list(db_user.recovery_codes_hashes or [])
        )
        if matched:
            db_user.recovery_codes_hashes = remaining
            db.commit()
            verified = True
    if not verified:
        record_auth_audit_safely(db, "login_failed", user_id=db_user.id, request=request)
        raise _error(401, "invalid_2fa_code", "动态码或恢复码无效")
    return issue_session_cookie(
        response,
        user_id=db_user.id,
        username=db_user.username,
        role=db_user.role,
        totp_enabled=True,
        db=db,
        request=request,
        audit_event="totp_verified",
    )
