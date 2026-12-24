"""DB-free unit tests for Phase O passkey helpers (challenge store, origins, options)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.api.auth_passkey import (
    PURPOSE_LOGIN,
    PURPOSE_REGISTER,
    _extract_transports,
    consume_challenge,
    parse_origins,
    store_challenge,
)


def test_parse_origins_splits_and_cleans():
    assert parse_origins("https://a.example, https://b.example ,") == [
        "https://a.example",
        "https://b.example",
    ]
    assert parse_origins("") == []
    assert parse_origins(None) == []


def test_challenge_is_single_use_and_purpose_bound():
    challenge_id = store_challenge(b"challenge-bytes", purpose=PURPOSE_LOGIN, user_id=7)
    entry = consume_challenge(challenge_id, purpose=PURPOSE_LOGIN)
    assert entry is not None
    assert entry.user_id == 7
    assert entry.challenge
    # single-use: second consume fails
    assert consume_challenge(challenge_id, purpose=PURPOSE_LOGIN) is None

    # wrong purpose fails and is consumed
    reg_id = store_challenge(b"register-challenge", purpose=PURPOSE_REGISTER)
    assert consume_challenge(reg_id, purpose=PURPOSE_LOGIN) is None
    assert consume_challenge(reg_id, purpose=PURPOSE_REGISTER) is None


def test_challenge_expiry():
    expired_id = store_challenge(b"expired", purpose=PURPOSE_LOGIN, ttl_seconds=-1)
    assert consume_challenge(expired_id, purpose=PURPOSE_LOGIN) is None
    stored = store_challenge(b"valid", purpose=PURPOSE_LOGIN, ttl_seconds=300)
    entry = consume_challenge(stored, purpose=PURPOSE_LOGIN)
    assert entry is not None
    assert entry.expires_at > datetime.now(UTC) + timedelta(seconds=60)


def test_extract_transports_filters_unknown_values():
    assert _extract_transports({"response": {"transports": ["internal", "usb", "bogus"]}}) == [
        "internal",
        "usb",
    ]
    assert _extract_transports({"response": {}}) == []
    assert _extract_transports({}) == []
    assert _extract_transports({"response": {"transports": "internal"}}) == []


def test_login_options_endpoint_without_db_query_returns_public_key_options():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # No username -> no DB lookup -> works offline; challenge is stored server-side.
    r = client.post("/api/v1/auth/passkey/login/options")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["challenge_id"]
    options = body["options"]
    assert options["rpId"] == "localhost"
    assert options["challenge"]
    assert "timeout" in options


def test_login_verify_with_unknown_challenge_is_rejected():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    r = client.post(
        "/api/v1/auth/passkey/login/verify",
        json={"challenge_id": "deadbeefdeadbeef", "credential": {"id": "x"}},
    )
    assert r.status_code == 400
    assert r.json()["detail"]["error"]["code"] == "invalid_challenge"


@pytest.mark.parametrize("missing", ["challenge_id", "credential"])
def test_login_verify_schema_validation(missing: str):
    from fastapi.testclient import TestClient

    from app.main import app

    payload = {"challenge_id": "deadbeefdeadbeef", "credential": {"id": "x"}}
    payload.pop(missing)
    r = TestClient(app).post("/api/v1/auth/passkey/login/verify", json=payload)
    assert r.status_code == 422
