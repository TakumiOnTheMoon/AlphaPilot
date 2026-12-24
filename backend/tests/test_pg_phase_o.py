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


def test_passkey_register_login_list_delete_flow(monkeypatch):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from webauthn.helpers import bytes_to_base64url

    import app.api.auth_passkey as passkey_api
    from app.main import app
    from app.worker.create_admin import create_admin

    _enable_auth_env(monkeypatch)
    username = f"pk-{uuid4().hex[:8]}"
    password = "test-password-123"
    create_admin(username=username, password=password)

    fake_credential_id = b"credential-" + uuid4().bytes
    fake_cred_id_b64 = bytes_to_base64url(fake_credential_id)

    def fake_verify_registration(
        *, credential, expected_challenge, expected_rp_id, expected_origin, **_kwargs
    ):
        assert expected_challenge  # bytes from the stored challenge
        return SimpleNamespace(
            credential_id=fake_credential_id,
            credential_public_key=b"pubkey-bytes",
            sign_count=0,
        )

    def fake_verify_auth(
        *,
        credential,
        expected_challenge,
        expected_rp_id,
        expected_origin,
        credential_public_key,
        credential_current_sign_count,
        **_kwargs,
    ):
        assert credential_public_key == b"pubkey-bytes"
        return SimpleNamespace(new_sign_count=credential_current_sign_count + 1)

    monkeypatch.setattr(passkey_api, "verify_registration_response", fake_verify_registration)
    monkeypatch.setattr(passkey_api, "verify_authentication_response", fake_verify_auth)
    try:
        client = TestClient(app)
        # 1) password login to manage passkeys
        r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200
        assert r.json()["authenticated"] is True

        # 2) registration options for the logged-in user
        r_opt = client.post("/api/v1/auth/passkey/register/options")
        assert r_opt.status_code == 200, r_opt.text
        opt_body = r_opt.json()
        assert opt_body["options"]["rp"]["id"] == "localhost"
        assert opt_body["challenge_id"]

        # 3) verify registration (library verification monkeypatched)
        r_ver = client.post(
            "/api/v1/auth/passkey/register/verify",
            json={
                "challenge_id": opt_body["challenge_id"],
                "credential": {
                    "id": fake_cred_id_b64,
                    "response": {"transports": ["internal", "usb"]},
                },
                "device_name": "MacBook Touch ID",
            },
        )
        assert r_ver.status_code == 200, r_ver.text
        pk_body = r_ver.json()
        assert pk_body["device_name"] == "MacBook Touch ID"
        assert sorted(pk_body["transports"]) == ["internal", "usb"]
        pk_id = pk_body["id"]

        # 4) challenge is single-use (replay rejected)
        r_replay = client.post(
            "/api/v1/auth/passkey/register/verify",
            json={"challenge_id": opt_body["challenge_id"], "credential": {"id": fake_cred_id_b64}},
        )
        assert r_replay.status_code == 400
        assert r_replay.json()["detail"]["error"]["code"] == "invalid_challenge"

        # 5) list
        listed = client.get("/api/v1/auth/passkey/list").json()
        assert [p["id"] for p in listed] == [pk_id]

        # 6) logout then passkey login (public options + verify)
        client.post("/api/v1/auth/logout")
        assert client.get("/api/v1/accounts").status_code == 401
        r_lo = client.post("/api/v1/auth/passkey/login/options", json={"username": username})
        assert r_lo.status_code == 200, r_lo.text
        lo_body = r_lo.json()
        allow = lo_body["options"]["allowCredentials"]
        assert allow and allow[0]["id"] == fake_cred_id_b64
        r_lv = client.post(
            "/api/v1/auth/passkey/login/verify",
            json={"challenge_id": lo_body["challenge_id"], "credential": {"id": fake_cred_id_b64}},
        )
        assert r_lv.status_code == 200, r_lv.text
        assert r_lv.json()["authenticated"] is True
        assert client.get("/api/v1/accounts").status_code == 200

        # 7) sign_count incremented + last_used_at recorded
        listed2 = client.get("/api/v1/auth/passkey/list").json()
        assert listed2[0]["sign_count"] == 1
        assert listed2[0]["last_used_at"] is not None

        # 8) delete passkey -> login with it now rejected
        r_del = client.delete(f"/api/v1/auth/passkey/{pk_id}")
        assert r_del.status_code == 200
        assert client.get("/api/v1/auth/passkey/list").json() == []
        r_lo2 = client.post("/api/v1/auth/passkey/login/options", json={"username": username})
        r_lv2 = client.post(
            "/api/v1/auth/passkey/login/verify",
            json={
                "challenge_id": r_lo2.json()["challenge_id"],
                "credential": {"id": fake_cred_id_b64},
            },
        )
        assert r_lv2.status_code == 401
    finally:
        _disable_auth_env(monkeypatch)


def test_journal_stats_and_screener_api():
    """Phase O-3/O-4: journal-stats FIFO derivation + screener filters over seeded mock data."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)

    # ---- journal-stats ----
    acc = client.post("/api/v1/accounts", json={"name": f"journal-{uuid4().hex[:8]}"})
    assert acc.status_code == 201, acc.text
    acc_id = acc.json()["id"]
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]

    def post(tx_type: str, **kw):
        payload = {"account_id": acc_id, "tx_type": tx_type, "security_id": sec_id}
        payload.update(kw)
        r = client.post("/api/v1/ledger/transactions", json=payload)
        assert r.status_code == 201, (tx_type, r.text)
        return r.json()

    post("BUY", quantity=100, price=10, fee=5, business_time="2026-01-10T09:30:00Z")
    post("SELL", quantity=100, price=12, fee=6, business_time="2026-01-20T09:30:00Z")

    res = client.get("/api/v1/portfolio/journal-stats", params={"account_id": acc_id})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["cost_basis_method"] == "fifo"
    assert body["closed_trade_count"] == 1
    assert body["winning_trades"] == 1
    assert body["win_rate_pct"] == pytest.approx(100.0)
    assert body["realized_pnl"] == pytest.approx(189.0)
    assert body["trades"][0]["code"] == "600000"
    assert body["trades"][0]["holding_days"] == 10

    ranged = client.get(
        "/api/v1/portfolio/journal-stats", params={"account_id": acc_id, "range": "1M"}
    )
    assert ranged.status_code == 200, ranged.text
    assert ranged.json()["range"] == "1M"
    bad = client.get(
        "/api/v1/portfolio/journal-stats", params={"account_id": acc_id, "range": "BOGUS"}
    )
    assert bad.status_code == 422

    # ---- screener ----
    scr = client.get("/api/v1/market/screener", params={"limit": 5})
    assert scr.status_code == 200, scr.text
    sbody = scr.json()
    assert sbody["total"] >= 1
    assert len(sbody["items"]) <= 5
    assert all(i["code"] for i in sbody["items"])
    changes = [i["change_pct"] for i in sbody["items"] if i["change_pct"] is not None]
    assert changes == sorted(changes, reverse=True)
    st_only = client.get("/api/v1/market/screener", params={"only_st": True})
    assert st_only.status_code == 200
    assert all(i["is_st"] for i in st_only.json()["items"])
