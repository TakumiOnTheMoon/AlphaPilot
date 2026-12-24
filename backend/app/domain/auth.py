"""Phase N: password hashing and signed session tokens (pure functions, stdlib only).

No third-party crypto dependency: PBKDF2-HMAC-SHA256 password hashes and
HMAC-SHA256 signed, base64url-encoded JSON session tokens. Never logs secrets.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

PBKDF2_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 210_000
SALT_BYTES = 16
TOKEN_MAX_LENGTH = 4096
MIN_SECRET_LENGTH = 8


class TokenError(ValueError):
    """Raised when a session token is malformed, tampered with, or expired."""


def hash_password(
    password: str,
    *,
    salt: bytes | None = None,
    iterations: int = PBKDF2_ITERATIONS,
) -> str:
    """Return a salted PBKDF2-HMAC-SHA256 hash string (never stores plaintext)."""
    if not password:
        raise ValueError("密码不能为空")
    if iterations <= 0:
        raise ValueError("iterations 必须大于 0")
    salt = salt if salt is not None else secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{PBKDF2_ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """Constant-time verification of a password against a stored hash string."""
    if not password or not stored:
        return False
    try:
        algorithm, iterations_text, salt_hex, digest_hex = stored.split("$")
        if algorithm != PBKDF2_ALGORITHM:
            return False
        iterations = int(iterations_text)
        if iterations <= 0 or iterations > 5_000_000:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, AttributeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


@dataclass(frozen=True)
class SessionToken:
    """Verified session token payload."""

    user_id: int
    username: str
    role: str
    issued_at: int
    expires_at: int
    purpose: str = "session"
    session_id: str | None = None


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _now_timestamp(now: datetime | None) -> int:
    return int((now or datetime.now(UTC)).timestamp())


def sign_token(
    *,
    user_id: int,
    username: str,
    role: str,
    secret: str,
    expires_hours: float = 12.0,
    purpose: str = "session",
    session_id: str | None = None,
    now: datetime | None = None,
) -> str:
    """Sign a token: base64url(payload) + "." + base64url(hmac_sha256).

    `purpose` separates long-lived session cookies ("session") from short-lived MFA
    challenge tokens ("mfa"); a challenge token is never accepted as a session.
    """
    if not secret or len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"AUTH_SECRET_KEY 未配置或长度不足 {MIN_SECRET_LENGTH} 位")
    if expires_hours <= 0:
        raise ValueError("令牌有效期必须大于 0")
    issued = _now_timestamp(now)
    expires = issued + int(expires_hours * 3600)
    payload_data: dict[str, object] = {
        "sub": user_id,
        "u": username,
        "r": role,
        "iat": issued,
        "exp": expires,
        "typ": purpose,
    }
    if session_id:
        payload_data["sid"] = session_id
    payload = json.dumps(payload_data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    return f"{_b64encode(payload)}.{_b64encode(signature)}"


def verify_token(
    token: str, *, secret: str, now: datetime | None = None, purpose: str | None = None
) -> SessionToken:
    """Verify token signature and expiry; raises TokenError when invalid.

    When `purpose` is given, the token's `typ` claim must match exactly.
    """
    if not secret:
        raise TokenError("AUTH_SECRET_KEY 未配置")
    if not token or len(token) > TOKEN_MAX_LENGTH or "." not in token:
        raise TokenError("无效的会话令牌")
    payload_part, _, signature_part = token.partition(".")
    try:
        payload = _b64decode(payload_part)
        signature = _b64decode(signature_part)
    except (ValueError, binascii.Error) as exc:
        raise TokenError("无效的会话令牌") from exc
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        raise TokenError("会话令牌校验失败")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("会话令牌内容无效") from exc
    if not isinstance(data, dict):
        raise TokenError("会话令牌内容无效")
    sub = data.get("sub")
    username = data.get("u")
    role = data.get("r")
    expires = data.get("exp")
    issued = data.get("iat")
    typ = data.get("typ", "session")
    sid_raw = data.get("sid")
    if sid_raw is not None and not isinstance(sid_raw, str):
        raise TokenError("会话令牌字段缺失")
    session_id = sid_raw if isinstance(sid_raw, str) and sid_raw else None
    if (
        isinstance(sub, bool)
        or not isinstance(sub, int)
        or not isinstance(username, str)
        or not isinstance(role, str)
        or isinstance(expires, bool)
        or not isinstance(expires, int)
        or not isinstance(typ, str)
    ):
        raise TokenError("会话令牌字段缺失")
    if purpose is not None and typ != purpose:
        raise TokenError("令牌用途不匹配")
    now_ts = _now_timestamp(now)
    if expires <= now_ts:
        raise TokenError("会话已过期，请重新登录")
    return SessionToken(
        user_id=sub,
        username=username,
        role=role,
        issued_at=int(issued)
        if isinstance(issued, int) and not isinstance(issued, bool)
        else now_ts,
        expires_at=expires,
        purpose=typ,
        session_id=session_id,
    )
