"""DB-free unit tests for Phase N auth: password hashing, token signing, auth gating."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app.domain.auth import (
    TokenError,
    hash_password,
    sign_token,
    verify_password,
    verify_token,
)

SECRET = "unit-test-secret-key-1234567890"


def test_password_hash_and_verify_roundtrip():
    hashed = hash_password("s3cret-pass!")
    assert hashed.startswith("pbkdf2_sha256$")
    assert "s3cret-pass!" not in hashed
    assert verify_password("s3cret-pass!", hashed) is True
    assert verify_password("wrong-pass", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password("s3cret-pass!", "") is False
    # salted: same password produces a different hash each time
    assert hash_password("s3cret-pass!") != hashed


def test_verify_password_rejects_malformed_hashes():
    assert verify_password("x", "not-a-hash") is False
    assert verify_password("x", "pbkdf2_sha256$0$aa$bb") is False
    assert verify_password("x", "md5$1$aa$bb") is False
    assert verify_password("x", "pbkdf2_sha256$1$zz$bb") is False


def test_hash_password_rejects_empty_or_bad_iterations():
    with pytest.raises(ValueError):
        hash_password("")
    with pytest.raises(ValueError):
        hash_password("abc", iterations=0)


def test_sign_and_verify_token_roundtrip():
    now = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    token = sign_token(
        user_id=7, username="admin", role="admin", secret=SECRET, expires_hours=2, now=now
    )
    payload = verify_token(token, secret=SECRET, now=now + timedelta(hours=1))
    assert payload.user_id == 7
    assert payload.username == "admin"
    assert payload.role == "admin"
    assert payload.expires_at == int(now.timestamp()) + 7200


def test_verify_token_rejects_tampered_or_wrong_secret():
    now = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    token = sign_token(user_id=1, username="admin", role="admin", secret=SECRET, now=now)
    payload_part, _, signature_part = token.partition(".")
    tampered = f"{payload_part[:-2]}xx.{signature_part}"
    with pytest.raises(TokenError):
        verify_token(tampered, secret=SECRET, now=now)
    with pytest.raises(TokenError):
        verify_token(token, secret="other-secret-key-000", now=now)
    with pytest.raises(TokenError):
        verify_token("garbage", secret=SECRET, now=now)
    with pytest.raises(TokenError):
        verify_token("", secret=SECRET, now=now)


def test_verify_token_rejects_expired():
    now = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    token = sign_token(
        user_id=1, username="admin", role="admin", secret=SECRET, expires_hours=1, now=now
    )
    with pytest.raises(TokenError):
        verify_token(token, secret=SECRET, now=now + timedelta(hours=2))


def test_sign_token_requires_strong_secret():
    with pytest.raises(ValueError):
        sign_token(user_id=1, username="a", role="admin", secret="")
    with pytest.raises(ValueError):
        sign_token(user_id=1, username="a", role="admin", secret="short")
    with pytest.raises(ValueError):
        sign_token(user_id=1, username="a", role="admin", secret=SECRET, expires_hours=0)


def test_require_auth_gating_depends_on_setting(monkeypatch):
    from app.api.deps import CurrentUser, require_auth
    from app.core.config import get_settings

    guest = CurrentUser(
        user_id=None, username="local", role="admin", authenticated=False, auth_required=False
    )
    authed = CurrentUser(
        user_id=1, username="admin", role="admin", authenticated=True, auth_required=True
    )
    # authenticated users always pass
    assert require_auth(authed).user_id == 1

    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    assert require_auth(guest).auth_required is False

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    try:
        with pytest.raises(HTTPException) as excinfo:
            require_auth(guest)
        assert excinfo.value.status_code == 401
        assert excinfo.value.detail["error"]["code"] == "unauthorized"
    finally:
        monkeypatch.delenv("AUTH_REQUIRED", raising=False)
        get_settings.cache_clear()


def test_auth_me_endpoint_reflects_setting_without_db(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()
    client = TestClient(app)
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["auth_required"] is False
    assert body["authenticated"] is False

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    try:
        r2 = client.get("/api/v1/auth/me")
        assert r2.status_code == 200
        assert r2.json()["auth_required"] is True
        assert r2.json()["authenticated"] is False
    finally:
        monkeypatch.delenv("AUTH_REQUIRED", raising=False)
        get_settings.cache_clear()
