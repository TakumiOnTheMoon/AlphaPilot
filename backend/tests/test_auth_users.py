"""Admin-only multi-user management API (create, list, update, last-admin guard)."""

from __future__ import annotations

import os
import uuid

import pytest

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


@pytest.fixture(autouse=True)
def _auth_env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "auth-users-test-secret-1234567890")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()


def _make_admin(client, username: str, password: str):
    from app.db.models import User
    from app.db.session import session_scope
    from app.domain.auth import hash_password

    with session_scope() as session:
        user = User(
            username=username, password_hash=hash_password(password), role="admin", is_active=True
        )
        session.add(user)
        session.flush()
        uid = user.id
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return uid


def _cleanup_users(*usernames: str) -> None:
    from sqlalchemy import delete, select

    from app.db.models import AuthAuditLog, AuthSession, User, UserPasskey
    from app.db.session import session_scope

    with session_scope() as session:
        ids = session.execute(select(User.id).where(User.username.in_(usernames))).scalars().all()
        if ids:
            session.execute(delete(AuthAuditLog).where(AuthAuditLog.user_id.in_(ids)))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_(ids)))
            session.execute(delete(UserPasskey).where(UserPasskey.user_id.in_(ids)))
            session.execute(delete(User).where(User.id.in_(ids)))


def test_admin_user_management_lifecycle():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    admin_name = f"admin_{tag}"
    viewer_name = f"viewer_{tag}"
    renamed = f"renamed_{tag}"
    _make_admin(client, admin_name, "admin-pass-123")
    try:
        assert TestClient(app).get("/api/v1/auth/users").status_code == 401
        r = client.post("/api/v1/auth/users", json={"username": viewer_name, "role": "viewer"})
        assert r.status_code == 200
        body = r.json()
        generated = body["generated_password"]
        assert len(generated) >= 16
        viewer_id = body["user"]["id"]
        assert body["user"]["role"] == "viewer"
        assert "password_hash" not in body["user"]

        # generated password works for login, viewer cannot manage users
        viewer_client = TestClient(app)
        login = viewer_client.post(
            "/api/v1/auth/login", json={"username": viewer_name, "password": generated}
        )
        assert login.status_code == 200
        assert viewer_client.get("/api/v1/auth/users").status_code == 403
        assert (
            viewer_client.post("/api/v1/auth/users", json={"username": f"x_{tag}"}).status_code
            == 403
        )

        listed = client.get("/api/v1/auth/users").json()
        assert listed["total"] >= 2
        assert all("password_hash" not in u for u in listed["items"])

        dup = client.post("/api/v1/auth/users", json={"username": viewer_name})
        assert dup.status_code == 409

        upd = client.patch(
            f"/api/v1/auth/users/{viewer_id}",
            json={"username": renamed, "role": "admin", "is_active": False},
        )
        assert upd.status_code == 200
        assert upd.json()["username"] == renamed
        assert upd.json()["role"] == "admin"
        assert upd.json()["is_active"] is False

        # disabled user cannot log in
        assert (
            TestClient(app)
            .post("/api/v1/auth/login", json={"username": renamed, "password": generated})
            .status_code
            == 401
        )
    finally:
        _cleanup_users(admin_name, viewer_name, renamed)


def test_last_active_admin_cannot_be_disabled_or_demoted():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    admin_name = f"admin_{tag}"
    admin_id = _make_admin(client, admin_name, "admin-pass-456")
    try:
        assert (
            client.patch(f"/api/v1/auth/users/{admin_id}", json={"is_active": False}).status_code
            == 409
        )
        assert (
            client.patch(f"/api/v1/auth/users/{admin_id}", json={"role": "viewer"}).status_code
            == 409
        )
        assert (
            client.post("/api/v1/auth/users", json={"username": f"bad role_{tag}"}).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/auth/users", json={"username": f"weak_{tag}", "password": "short"}
            ).status_code
            == 422
        )
    finally:
        _cleanup_users(admin_name)
