"""Phase O PostgreSQL integration: migration 0011 + TOTP 2FA two-step login flow."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import inspect

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        with create_engine(DATABASE_URL).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]

TEST_SECRET = "pg-test-auth-secret-0123456789"


def _enable_auth_env(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", TEST_SECRET)
    get_settings.cache_clear()


def _disable_auth_env(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    get_settings.cache_clear()


def test_migration_0011_roundtrip():
    """0011_auth_mfa_passkeys must add/drop TOTP columns + user_passkeys cleanly."""
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0010_users_auth")
    insp = inspect(get_engine())
    assert "user_passkeys" not in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("users")}
    assert "totp_enabled" not in cols
    assert "recovery_codes_hashes" not in cols

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "user_passkeys" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("users")}
    assert {
        "totp_enabled",
        "totp_secret_encrypted",
        "totp_verified_at",
        "recovery_codes_hashes",
    } <= cols
    pcols = {c["name"] for c in insp.get_columns("user_passkeys")}
    assert {
        "id",
        "user_id",
        "credential_id",
        "public_key",
        "sign_count",
        "transports",
        "device_name",
        "last_used_at",
    } <= pcols
    uqs = {uq["name"] for uq in insp.get_unique_constraints("user_passkeys")}
    assert "uq_user_passkeys_credential_id" in uqs


def test_totp_2fa_two_step_login_flow(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.models import User
    from app.db.session import session_scope
    from app.domain.totp import totp_now
    from app.main import app
    from app.worker.create_admin import create_admin

    _enable_auth_env(monkeypatch)
    username = f"mfa-{uuid4().hex[:8]}"
    password = "test-password-123"
    create_admin(username=username, password=password)
    try:
        client = TestClient(app)
        # 1) single-step login while 2FA is disabled
        r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        assert r.json()["authenticated"] is True
        assert r.json()["mfa_required"] is False

        # 2) setup: pending secret + otpauth URI, not enabled yet
        r_setup = client.post("/api/v1/auth/2fa/setup")
        assert r_setup.status_code == 200, r_setup.text
        secret = r_setup.json()["secret"]
        assert r_setup.json()["otpauth_uri"].startswith("otpauth://totp/")
        assert client.get("/api/v1/auth/2fa/status").json()["totp_enabled"] is False

        good = totp_now(secret)
        wrong = str((int(good) + 1) % 1000000).zfill(6)
        r_bad = client.post("/api/v1/auth/2fa/enable", json={"code": wrong})
        assert r_bad.status_code == 400
        assert r_bad.json()["detail"]["error"]["code"] == "invalid_totp"

        # 3) enable with the first valid code -> recovery codes returned once
        r_en = client.post("/api/v1/auth/2fa/enable", json={"code": totp_now(secret)})
        assert r_en.status_code == 200, r_en.text
        enable_body = r_en.json()
        assert enable_body["totp_enabled"] is True
        assert len(enable_body["recovery_codes"]) == 8
        status = client.get("/api/v1/auth/2fa/status").json()
        assert status["totp_enabled"] is True
        assert status["recovery_codes_remaining"] == 8

        # DB stores only the encrypted secret and PBKDF2 recovery-code hashes
        with session_scope() as session:
            user = session.execute(select(User).where(User.username == username)).scalars().one()
            assert user.totp_enabled is True
            assert user.totp_secret_encrypted is not None
            assert secret not in user.totp_secret_encrypted
            assert len(user.recovery_codes_hashes) == 8
            assert all(h.startswith("pbkdf2_sha256$") for h in user.recovery_codes_hashes)

        # 4) logout -> password login now yields an MFA challenge (no session)
        client.post("/api/v1/auth/logout")
        r_login = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        )
        assert r_login.status_code == 200
        login_body = r_login.json()
        assert login_body["authenticated"] is False
        assert login_body["mfa_required"] is True
        challenge = login_body["mfa_challenge_token"]
        assert challenge
        assert client.get("/api/v1/accounts").status_code == 401

        # 5) wrong code rejected on the second step
        r_vbad = client.post(
            "/api/v1/auth/2fa/verify-login",
            json={"mfa_challenge_token": challenge, "code": wrong},
        )
        assert r_vbad.status_code == 401
        assert r_vbad.json()["detail"]["error"]["code"] == "invalid_2fa_code"

        # 6) valid TOTP code -> real session cookie
        r_v = client.post(
            "/api/v1/auth/2fa/verify-login",
            json={"mfa_challenge_token": challenge, "code": totp_now(secret)},
        )
        assert r_v.status_code == 200, r_v.text
        assert r_v.json()["authenticated"] is True
        assert client.get("/api/v1/accounts").status_code == 200

        # 7) recovery code works exactly once (remaining count decrements)
        client.post("/api/v1/auth/logout")
        challenge2 = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        ).json()["mfa_challenge_token"]
        recovery_code = enable_body["recovery_codes"][0]
        r_rc = client.post(
            "/api/v1/auth/2fa/verify-login",
            json={"mfa_challenge_token": challenge2, "code": recovery_code},
        )
        assert r_rc.status_code == 200, r_rc.text
        assert client.get("/api/v1/auth/2fa/status").json()["recovery_codes_remaining"] == 7

        client.post("/api/v1/auth/logout")
        challenge3 = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        ).json()["mfa_challenge_token"]
        r_rc2 = client.post(
            "/api/v1/auth/2fa/verify-login",
            json={"mfa_challenge_token": challenge3, "code": recovery_code},
        )
        assert r_rc2.status_code == 401  # consumed code cannot be reused

        # 8) disable 2FA with password -> single-step login again
        r_v3 = client.post(
            "/api/v1/auth/2fa/verify-login",
            json={"mfa_challenge_token": challenge3, "code": totp_now(secret)},
        )
        assert r_v3.status_code == 200, r_v3.text
        r_dis = client.post("/api/v1/auth/2fa/disable", json={"password": password})
        assert r_dis.status_code == 200
        assert r_dis.json()["totp_enabled"] is False
        client.post("/api/v1/auth/logout")
        r_final = client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        )
        assert r_final.status_code == 200
        assert r_final.json()["authenticated"] is True
        assert r_final.json()["mfa_required"] is False
    finally:
        _disable_auth_env(monkeypatch)
