"""Phase O: WebAuthn passkey registration / login / management (webauthn library).

Challenges are short-lived (default 5 min), single-use and kept in an in-process store
(single backend process). Passkey login is strong authentication by itself: it issues
the normal session cookie directly and never triggers the TOTP 2FA prompt.
"""

from __future__ import annotations

import base64
import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.api.auth import AuthMeOut, issue_session_cookie
from app.api.deps import CurrentUser, get_db, require_authenticated_user
from app.core.config import get_settings
from app.db.models import User, UserPasskey
from app.services.auth_sessions import record_auth_audit_safely

router = APIRouter(tags=["auth"])

PURPOSE_REGISTER = "register"
PURPOSE_LOGIN = "login"
_VALID_TRANSPORTS = {item.value for item in AuthenticatorTransport}


@dataclass(frozen=True)
class ChallengeEntry:
    challenge: str  # base64url(encoded challenge bytes)
    purpose: str
    user_id: int | None
    expires_at: datetime


_CHALLENGE_LOCK = threading.Lock()
_CHALLENGES: dict[str, ChallengeEntry] = {}


def store_challenge(
    challenge: bytes, *, purpose: str, user_id: int | None = None, ttl_seconds: int | None = None
) -> str:
    """Store a one-time challenge (default 5 min TTL) and return its id."""
    settings = get_settings()
    ttl = (
        int(ttl_seconds)
        if ttl_seconds is not None
        else int(settings.webauthn_challenge_ttl_seconds)
    )
    now = datetime.now(UTC)
    entry = ChallengeEntry(
        challenge=bytes_to_base64url(challenge),
        purpose=purpose,
        user_id=user_id,
        expires_at=now + timedelta(seconds=ttl),
    )
    challenge_id = uuid4().hex
    with _CHALLENGE_LOCK:
        for key in [k for k, v in _CHALLENGES.items() if v.expires_at <= now]:
            _CHALLENGES.pop(key, None)
        _CHALLENGES[challenge_id] = entry
    return challenge_id


def consume_challenge(challenge_id: str, *, purpose: str) -> ChallengeEntry | None:
    """Pop a challenge (single-use); returns None when missing/expired/wrong purpose."""
    with _CHALLENGE_LOCK:
        entry = _CHALLENGES.pop(challenge_id, None)
    if entry is None or entry.expires_at <= datetime.now(UTC) or entry.purpose != purpose:
        return None
    return entry


def parse_origins(raw: str | None) -> list[str]:
    """Split comma-separated WEBAUTHN_ORIGIN into a clean list of origins."""
    return [item.strip() for item in (raw or "").split(",") if item.strip()]


class RegisterVerifyIn(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=128)
    credential: dict[str, Any]
    device_name: str | None = Field(default=None, max_length=128)


class LoginOptionsIn(BaseModel):
    username: str | None = Field(default=None, max_length=64)


class LoginVerifyIn(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=128)
    credential: dict[str, Any]


class PasskeyOptionsOut(BaseModel):
    challenge_id: str
    options: dict[str, Any]


class PasskeyOut(BaseModel):
    id: int
    device_name: str | None = None
    transports: list[str] = Field(default_factory=list)
    sign_count: int = 0
    created_at: datetime
    last_used_at: datetime | None = None


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _origins() -> list[str]:
    origins = parse_origins(get_settings().webauthn_origin)
    if not origins:
        raise _error(503, "passkey_not_configured", "服务端未配置 WEBAUTHN_ORIGIN")
    return origins


def _current_db_user(db: Session, user: CurrentUser) -> User:
    if user.user_id is None:
        raise _error(401, "unauthorized", "请先登录后再操作")
    db_user = db.get(User, user.user_id)
    if db_user is None or not db_user.is_active:
        raise _error(401, "unauthorized", "用户不存在或已停用")
    return db_user


def _passkey_descriptor(pk: UserPasskey) -> PublicKeyCredentialDescriptor:
    transports = [
        AuthenticatorTransport(value)
        for value in (pk.transports or [])
        if isinstance(value, str) and value in _VALID_TRANSPORTS
    ]
    return PublicKeyCredentialDescriptor(
        id=base64url_to_bytes(pk.credential_id),
        transports=transports or None,
    )


def _extract_transports(credential: dict[str, Any]) -> list[str]:
    response = credential.get("response")
    raw = response.get("transports") if isinstance(response, dict) else None
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if str(item) in _VALID_TRANSPORTS]


def _passkey_out(pk: UserPasskey) -> PasskeyOut:
    return PasskeyOut(
        id=pk.id,
        device_name=pk.device_name,
        transports=[str(t) for t in (pk.transports or [])],
        sign_count=int(pk.sign_count or 0),
        created_at=pk.created_at,
        last_used_at=pk.last_used_at,
    )


@router.post("/auth/passkey/register/options", response_model=PasskeyOptionsOut)
def passkey_register_options(
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> PasskeyOptionsOut:
    """Create WebAuthn registration options for the logged-in user (5 min challenge)."""
    settings = get_settings()
    db_user = _current_db_user(db, user)
    existing = (
        db.execute(select(UserPasskey).where(UserPasskey.user_id == db_user.id)).scalars().all()
    )
    options = generate_registration_options(
        rp_id=settings.webauthn_rp_id,
        rp_name=settings.webauthn_rp_name,
        user_id=str(db_user.id).encode("utf-8"),
        user_name=db_user.username,
        user_display_name=db_user.username,
        exclude_credentials=[_passkey_descriptor(pk) for pk in existing],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    challenge_id = store_challenge(options.challenge, purpose=PURPOSE_REGISTER, user_id=db_user.id)
    return PasskeyOptionsOut(
        challenge_id=challenge_id,
        options=json.loads(options_to_json(options)),
    )


@router.post("/auth/passkey/register/verify", response_model=PasskeyOut)
def passkey_register_verify(
    payload: RegisterVerifyIn,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> PasskeyOut:
    """Verify the registration attestation and persist the credential."""
    settings = get_settings()
    db_user = _current_db_user(db, user)
    entry = consume_challenge(payload.challenge_id, purpose=PURPOSE_REGISTER)
    if entry is None or entry.user_id != db_user.id:
        raise _error(400, "invalid_challenge", "注册挑战无效或已过期，请重试")
    try:
        verification = verify_registration_response(
            credential=payload.credential,
            expected_challenge=base64url_to_bytes(entry.challenge),
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=_origins(),
        )
    except Exception as exc:  # noqa: BLE001 - library raises several verification errors
        raise _error(400, "passkey_verification_failed", f"通行密钥校验失败: {exc}") from exc
    credential_id = bytes_to_base64url(verification.credential_id)
    existing = (
        db.execute(select(UserPasskey).where(UserPasskey.credential_id == credential_id))
        .scalars()
        .first()
    )
    if existing is not None:
        raise _error(409, "passkey_exists", "该设备已绑定通行密钥")
    pk = UserPasskey(
        user_id=db_user.id,
        credential_id=credential_id,
        public_key=base64.b64encode(verification.credential_public_key).decode("ascii"),
        sign_count=int(getattr(verification, "sign_count", 0) or 0),
        transports=_extract_transports(payload.credential),
        device_name=(payload.device_name or "").strip()[:128] or None,
    )
    db.add(pk)
    db.commit()
    db.refresh(pk)
    return _passkey_out(pk)


@router.post("/auth/passkey/login/options", response_model=PasskeyOptionsOut)
def passkey_login_options(
    payload: LoginOptionsIn | None = None,
    db: Session = Depends(get_db),
) -> PasskeyOptionsOut:
    """Public: create WebAuthn login options (username optional for discoverable passkeys)."""
    settings = get_settings()
    allow: list[PublicKeyCredentialDescriptor] = []
    user_id: int | None = None
    username = (payload.username or "").strip() if payload else ""
    if username:
        row = db.execute(select(User).where(User.username == username)).scalars().first()
        if row is not None and row.is_active:
            passkeys = (
                db.execute(select(UserPasskey).where(UserPasskey.user_id == row.id)).scalars().all()
            )
            allow = [_passkey_descriptor(pk) for pk in passkeys]
            user_id = row.id
    options = generate_authentication_options(
        rp_id=settings.webauthn_rp_id,
        allow_credentials=allow or None,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    challenge_id = store_challenge(options.challenge, purpose=PURPOSE_LOGIN, user_id=user_id)
    return PasskeyOptionsOut(
        challenge_id=challenge_id,
        options=json.loads(options_to_json(options)),
    )


@router.post("/auth/passkey/login/verify", response_model=AuthMeOut)
def passkey_login_verify(
    payload: LoginVerifyIn,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    """Public: verify a passkey assertion, update sign_count and issue the session cookie."""
    settings = get_settings()
    entry = consume_challenge(payload.challenge_id, purpose=PURPOSE_LOGIN)
    if entry is None:
        record_auth_audit_safely(db, "login_failed", request=request)
        raise _error(400, "invalid_challenge", "登录挑战无效或已过期，请重试")
    credential_id = str(payload.credential.get("id") or "")
    pk = (
        db.execute(select(UserPasskey).where(UserPasskey.credential_id == credential_id))
        .scalars()
        .first()
    )
    if pk is None:
        record_auth_audit_safely(db, "login_failed", request=request)
        raise _error(401, "invalid_passkey", "该通行密钥未绑定")
    db_user = db.get(User, pk.user_id)
    if db_user is None or not db_user.is_active:
        raise _error(401, "unauthorized", "用户不存在或已停用")
    try:
        verification = verify_authentication_response(
            credential=payload.credential,
            expected_challenge=base64url_to_bytes(entry.challenge),
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=_origins(),
            credential_public_key=base64.b64decode(pk.public_key),
            credential_current_sign_count=int(pk.sign_count or 0),
        )
    except Exception as exc:  # noqa: BLE001 - library raises several verification errors
        record_auth_audit_safely(db, "login_failed", user_id=db_user.id, request=request)
        raise _error(401, "passkey_verification_failed", f"通行密钥校验失败: {exc}") from exc
    new_sign_count = int(getattr(verification, "new_sign_count", 0) or 0)
    if pk.sign_count and new_sign_count and new_sign_count <= pk.sign_count:
        record_auth_audit_safely(db, "login_failed", user_id=db_user.id, request=request)
        raise _error(401, "passkey_cloned", "签名计数器异常，疑似密钥被克隆，已拒绝登录")
    pk.sign_count = max(int(pk.sign_count or 0), new_sign_count)
    pk.last_used_at = datetime.now(UTC)
    db.commit()
    return issue_session_cookie(
        response,
        user_id=db_user.id,
        username=db_user.username,
        role=db_user.role,
        totp_enabled=bool(db_user.totp_enabled),
        db=db,
        request=request,
        audit_event="passkey_login",
    )


@router.get("/auth/passkey/list", response_model=list[PasskeyOut])
def passkey_list(
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> list[PasskeyOut]:
    db_user = _current_db_user(db, user)
    rows = (
        db.execute(
            select(UserPasskey).where(UserPasskey.user_id == db_user.id).order_by(UserPasskey.id)
        )
        .scalars()
        .all()
    )
    return [_passkey_out(pk) for pk in rows]


@router.delete("/auth/passkey/{passkey_id}")
def passkey_delete(
    passkey_id: int,
    user: CurrentUser = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    db_user = _current_db_user(db, user)
    pk = db.get(UserPasskey, passkey_id)
    if pk is None or pk.user_id != db_user.id:
        raise _error(404, "not_found", f"passkey {passkey_id} not found")
    db.delete(pk)
    db.commit()
    return {"deleted": True, "id": passkey_id}
