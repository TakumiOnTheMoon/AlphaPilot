"""v0.23.0: stdlib authenticated symmetric encryption for per-user settings secrets.

Uses HMAC-SHA256 keystream (encrypt-then-MAC) with a random 16-byte nonce and version
prefix `v1:`. Master key comes only from `SETTINGS_ENCRYPTION_KEY` (default empty);
without it, all secret writes are refused and no plaintext ever hits the database.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from collections.abc import Mapping
from typing import Any

from app.core.config import get_settings

PREFIX = "v1:"
NONCE_BYTES = 16
TAG_BYTES = 32
MAX_SECRET_CHARS = 4096


class EncryptionNotConfigured(Exception):
    """Raised when SETTINGS_ENCRYPTION_KEY is missing."""


class DecryptionError(Exception):
    """Raised for malformed ciphertext, tampered data or wrong master key."""


def is_encryption_configured() -> bool:
    return bool((get_settings().settings_encryption_key or "").strip())


def _keys() -> tuple[bytes, bytes]:
    raw = (get_settings().settings_encryption_key or "").strip()
    if not raw:
        raise EncryptionNotConfigured("未配置 SETTINGS_ENCRYPTION_KEY，无法保存或读取加密凭证")
    return (
        hashlib.sha256(b"enc:" + raw.encode("utf-8")).digest(),
        hashlib.sha256(b"mac:" + raw.encode("utf-8")).digest(),
    )


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def _encrypt_bytes(plaintext: bytes) -> str:
    enc_key, mac_key = _keys()
    nonce = secrets.token_bytes(NONCE_BYTES)
    cipher = bytes(
        a ^ b for a, b in zip(plaintext, _keystream(enc_key, nonce, len(plaintext)), strict=True)
    )
    tag = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    return PREFIX + base64.urlsafe_b64encode(nonce + tag + cipher).decode("ascii")


def _decrypt_bytes(token: str) -> bytes:
    _, mac_key = _keys()
    if not token.startswith(PREFIX):
        raise DecryptionError("密文格式不合法")
    try:
        blob = base64.urlsafe_b64decode(token[len(PREFIX) :].encode("ascii"))
    except Exception as exc:  # noqa: BLE001 - convert to domain error
        raise DecryptionError("密文解码失败") from exc
    if len(blob) < NONCE_BYTES + TAG_BYTES:
        raise DecryptionError("密文长度不足")
    nonce, tag, cipher = (
        blob[:NONCE_BYTES],
        blob[NONCE_BYTES : NONCE_BYTES + TAG_BYTES],
        blob[NONCE_BYTES + TAG_BYTES :],
    )
    expected = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise DecryptionError("解密失败：主密钥不匹配或密文被篡改")
    enc_key, _ = _keys()
    return bytes(
        a ^ b for a, b in zip(cipher, _keystream(enc_key, nonce, len(cipher)), strict=True)
    )


def encrypt_secret_payload(payload: Mapping[str, Any] | str) -> str:
    """Encrypt a JSON mapping or text secret; never stores plaintext."""
    raw = (
        payload
        if isinstance(payload, str)
        else json.dumps(dict(payload), ensure_ascii=False, sort_keys=True)
    )
    if len(raw) > MAX_SECRET_CHARS:
        raise ValueError("密钥内容过长")
    return _encrypt_bytes(raw.encode("utf-8"))


def decrypt_secret_payload(token: str) -> dict[str, Any]:
    """Decrypt and parse JSON payload; raises DecryptionError on wrong key/tamper."""
    raw = _decrypt_bytes(token).decode("utf-8")
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise DecryptionError("密文内容不是合法 JSON") from exc
    if not isinstance(parsed, dict):
        raise DecryptionError("密文内容不是对象")
    return parsed


def mask_secret(value: str | None) -> str:
    """Return a non-reversible hint such as `****a3f9` (never expose full secret)."""
    if not value:
        return ""
    text = str(value).strip()
    if len(text) <= 4:
        return "****"
    return "****" + text[-4:]
