"""A22: secret crypto engine unit tests (empty key protection, roundtrip, wrong key, masking)."""

from __future__ import annotations

import pytest

from app.core import secret_crypto
from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_crypto_roundtrip_and_wrong_key(monkeypatch):
    assert secret_crypto.is_encryption_configured() is False
    with pytest.raises(secret_crypto.EncryptionNotConfigured):
        secret_crypto.encrypt_secret_payload({"token": "abc"})

    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "test-master-key-123")
    get_settings.cache_clear()
    assert secret_crypto.is_encryption_configured() is True
    payload = {"webhook_url": "https://example.invalid/hook?key=SECRET", "secret": "top-secret"}
    token = secret_crypto.encrypt_secret_payload(payload)
    assert token.startswith("v1:")
    assert "SECRET" not in token and "top-secret" not in token
    assert secret_crypto.decrypt_secret_payload(token) == payload
    assert secret_crypto.mask_secret("sk-123456a3f9") == "****a3f9"
    assert secret_crypto.mask_secret("abc") == "****"
    assert secret_crypto.mask_secret("") == ""

    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "different-master-key")
    get_settings.cache_clear()
    with pytest.raises(secret_crypto.DecryptionError):
        secret_crypto.decrypt_secret_payload(token)
