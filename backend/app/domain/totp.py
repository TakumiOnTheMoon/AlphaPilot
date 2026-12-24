"""Phase O: RFC 6238 TOTP, recovery codes and TOTP-secret encryption (stdlib only).

No third-party TOTP dependency: HMAC-SHA1 6-digit 30s codes with +/-1 window tolerance,
`otpauth://` provisioning URIs, one-time recovery codes (stored only as PBKDF2 hashes)
and symmetric encryption of the TOTP secret derived from `AUTH_SECRET_KEY`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import quote, urlencode

from app.domain.auth import PBKDF2_ITERATIONS, hash_password, verify_password

TOTP_DIGITS = 6
TOTP_STEP_SECONDS = 30
TOTP_WINDOW = 1
TOTP_ISSUER = "AlphaPilot"
TOTP_SECRET_BYTES = 20
RECOVERY_CODE_COUNT = 8
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no ambiguous 0/o/1/l/i
_ENCRYPTION_VERSION = "v1"


class TotpSecretError(ValueError):
    """Raised when an encrypted TOTP secret cannot be decrypted or is malformed."""


# ---------- base32 / TOTP ----------


def _b32decode(secret: str) -> bytes:
    text = secret.strip().replace(" ", "").upper()
    if not text:
        raise ValueError("TOTP 密钥为空")
    padding = "=" * (-len(text) % 8)
    return base64.b32decode(text + padding)


def generate_totp_secret() -> str:
    """Generate a new base32 TOTP secret (160-bit, no padding)."""
    raw = os.urandom(TOTP_SECRET_BYTES)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def hotp(key: bytes, counter: int, *, digits: int = TOTP_DIGITS) -> str:
    """RFC 4226 HOTP value for a counter (HMAC-SHA1, dynamic truncation)."""
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (
        ((digest[offset] & 0x7F) << 24)
        | ((digest[offset + 1] & 0xFF) << 16)
        | ((digest[offset + 2] & 0xFF) << 8)
        | (digest[offset + 3] & 0xFF)
    )
    return str(code_int % (10**digits)).zfill(digits)


def counter_at(at: datetime | None = None, *, step: int = TOTP_STEP_SECONDS) -> int:
    moment = at if at is not None else datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return int(moment.timestamp()) // step


def totp_at(secret: str, counter: int, *, digits: int = TOTP_DIGITS) -> str:
    """TOTP for an explicit time-step counter (used by tests and RFC vectors)."""
    return hotp(_b32decode(secret), counter, digits=digits)


def totp_now(
    secret: str,
    *,
    at: datetime | None = None,
    digits: int = TOTP_DIGITS,
    step: int = TOTP_STEP_SECONDS,
) -> str:
    """Current TOTP code for the secret."""
    return hotp(_b32decode(secret), counter_at(at, step=step), digits=digits)


def verify_totp(
    secret: str,
    code: str,
    *,
    at: datetime | None = None,
    window: int = TOTP_WINDOW,
    digits: int = TOTP_DIGITS,
    step: int = TOTP_STEP_SECONDS,
) -> bool:
    """Verify a 6-digit TOTP code with +/-window steps tolerance (constant-time)."""
    text = (code or "").strip().replace(" ", "")
    if len(text) != digits or not text.isdigit():
        return False
    try:
        key = _b32decode(secret)
    except ValueError:
        return False
    current = counter_at(at, step=step)
    matched = False
    for offset in range(-window, window + 1):
        candidate = hotp(key, current + offset, digits=digits)
        if hmac.compare_digest(candidate, text):
            matched = True
    return matched


def build_otpauth_uri(
    secret: str,
    *,
    account: str,
    issuer: str = TOTP_ISSUER,
    digits: int = TOTP_DIGITS,
    step: int = TOTP_STEP_SECONDS,
) -> str:
    """Build an `otpauth://totp/...` provisioning URI (Google Authenticator compatible)."""
    label = quote(f"{issuer}:{account}", safe="")
    query = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": digits,
            "period": step,
        }
    )
    return f"otpauth://totp/{label}?{query}"


# ---------- one-time recovery codes ----------


def _generate_code() -> str:
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_recovery_code(code: str) -> str:
    """Lower-case alphanumerics only (accepts `abcd-efgh`, `ABCD EFGH`, etc.)."""
    return "".join(ch for ch in (code or "").strip().lower() if ch.isalnum())


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> list[str]:
    """Generate `count` fresh one-time recovery codes (plaintext, shown once)."""
    return [_generate_code() for _ in range(count)]


def hash_recovery_codes(codes: Sequence[str], *, iterations: int = PBKDF2_ITERATIONS) -> list[str]:
    """Hash recovery codes with PBKDF2 (only hashes are ever persisted)."""
    return [hash_password(normalize_recovery_code(code), iterations=iterations) for code in codes]


def verify_and_consume_recovery_code(code: str, hashes: Sequence[str]) -> tuple[bool, list[str]]:
    """Verify a recovery code and return `(matched, remaining_hashes)`.

    A matched code is removed from the list, so it can never be used twice.
    """
    normalized = normalize_recovery_code(code)
    if not normalized:
        return False, list(hashes)
    for idx, stored in enumerate(hashes):
        if verify_password(normalized, stored):
            remaining = [h for i, h in enumerate(hashes) if i != idx]
            return True, remaining
    return False, list(hashes)


# ---------- symmetric encryption of the TOTP secret ----------


def _derive_keys(secret: str) -> tuple[bytes, bytes]:
    if not secret:
        raise TotpSecretError("AUTH_SECRET_KEY 未配置")
    key_enc = hmac.new(secret.encode("utf-8"), b"alphapilot-totp-enc-v1", hashlib.sha256).digest()
    key_mac = hmac.new(secret.encode("utf-8"), b"alphapilot-totp-mac-v1", hashlib.sha256).digest()
    return key_enc, key_mac


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def encrypt_totp_secret(plaintext: str, *, secret: str) -> str:
    """Encrypt a TOTP secret with a key derived from AUTH_SECRET_KEY (HMAC+CTR + tag)."""
    key_enc, key_mac = _derive_keys(secret)
    nonce = os.urandom(16)
    data = plaintext.encode("utf-8")
    stream = _keystream(key_enc, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream, strict=True))
    tag = hmac.new(key_mac, nonce + ciphertext, hashlib.sha256).digest()
    return ".".join(
        [
            _ENCRYPTION_VERSION,
            base64.urlsafe_b64encode(nonce).decode("ascii"),
            base64.urlsafe_b64encode(ciphertext).decode("ascii"),
            base64.urlsafe_b64encode(tag).decode("ascii"),
        ]
    )


def decrypt_totp_secret(token: str, *, secret: str) -> str:
    """Decrypt a previously `encrypt_totp_secret`-encrypted value (raises on tamper)."""
    key_enc, key_mac = _derive_keys(secret)
    parts = (token or "").split(".")
    if len(parts) != 4 or parts[0] != _ENCRYPTION_VERSION:
        raise TotpSecretError("TOTP 密钥密文格式无效")
    try:
        nonce = base64.urlsafe_b64decode(parts[1])
        ciphertext = base64.urlsafe_b64decode(parts[2])
        tag = base64.urlsafe_b64decode(parts[3])
    except ValueError as exc:
        raise TotpSecretError("TOTP 密钥密文格式无效") from exc
    expected = hmac.new(key_mac, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise TotpSecretError("TOTP 密钥校验失败")
    stream = _keystream(key_enc, nonce, len(ciphertext))
    data = bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TotpSecretError("TOTP 密钥解密失败") from exc
