"""Phase U PostgreSQL integration: migration 0018, auth sessions/audit, notifications, quotes."""

from __future__ import annotations

import os
from datetime import UTC, datetime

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
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_migration_0018_roundtrip():
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0017_sync_job_runs")
    names = set(inspect(get_engine()).get_table_names())
    assert "auth_sessions" not in names
    assert "auth_audit_logs" not in names

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    names = set(insp.get_table_names())
    assert {"auth_sessions", "auth_audit_logs"} <= names
    session_cols = {c["name"] for c in insp.get_columns("auth_sessions")}
    assert {
        "id",
        "user_id",
        "session_id",
        "ip_address",
        "user_agent",
        "created_at",
        "last_seen_at",
        "expires_at",
        "revoked_at",
    } <= session_cols
    audit_cols = {c["name"] for c in insp.get_columns("auth_audit_logs")}
    assert {"id", "user_id", "event_type", "ip_address", "user_agent", "created_at"} <= audit_cols
    assert "ix_auth_audit_logs_created_at" in {
        idx["name"] for idx in insp.get_indexes("auth_audit_logs")
    }
    command.downgrade(cfg, "0017_sync_job_runs")
    command.upgrade(cfg, "head")


def test_auth_sessions_revoke_and_audit_flow(monkeypatch):
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.db.models import AuthAuditLog, AuthSession
    from app.db.session import session_scope
    from app.main import app
    from app.worker.create_admin import create_admin
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    username = f"u-{uuid4().hex[:8]}"
    password = "phase-u-password-123"
    user_id, created = create_admin(username=username, password=password)
    assert created
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase-u-pg-secret-123456789")
    get_settings.cache_clear()

    c1 = TestClient(app)
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/131.0"}
    wrong = c1.post(
        "/api/v1/auth/login", json={"username": username, "password": "wrong"}, headers=headers
    )
    assert wrong.status_code == 401
    assert wrong.json()["detail"]["error"]["code"] == "invalid_credentials"

    login = c1.post(
        "/api/v1/auth/login", json={"username": username, "password": password}, headers=headers
    )
    assert login.status_code == 200, login.text
    assert login.json()["authenticated"] is True

    c2 = TestClient(app)
    r2 = c2.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"User-Agent": "Mozilla/5.0 (iPhone) Safari/604.1"},
    )
    assert r2.status_code == 200

    sessions = c1.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200, sessions.text
    body = sessions.json()
    assert body["total"] == 2
    assert sum(1 for s in body["items"] if s["is_current"]) == 1
    current = next(s for s in body["items"] if s["is_current"])
    other = next(s for s in body["items"] if not s["is_current"])
    assert current["user_agent"] == "Chrome · macOS"
    assert other["user_agent"] == "Safari · iOS"

    audit = c1.get("/api/v1/auth/audit-logs")
    assert audit.status_code == 200
    events = [row["event_type"] for row in audit.json()["items"]]
    assert "login_failed" in events and "login_success" in events

    revoke = c1.delete(f"/api/v1/auth/sessions/{other['id']}")
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["revoked"] is True and revoke.json()["current"] is False
    assert c2.get("/api/v1/accounts").status_code == 401
    assert c1.get("/api/v1/accounts").status_code == 200

    c3 = TestClient(app)
    r3 = c3.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r3.status_code == 200
    assert c3.get("/api/v1/accounts").status_code == 200
    revoke_others = c1.post("/api/v1/auth/sessions/revoke-others")
    assert revoke_others.status_code == 200, revoke_others.text
    assert revoke_others.json()["revoked_count"] == 1
    assert c3.get("/api/v1/accounts").status_code == 401
    assert c1.get("/api/v1/accounts").status_code == 200

    logout = c1.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert c1.get("/api/v1/accounts").status_code == 401
    with session_scope() as db:
        rows = (
            db.execute(select(AuthAuditLog).where(AuthAuditLog.user_id == user_id)).scalars().all()
        )
        types = {r.event_type for r in rows}
        assert {"login_failed", "login_success", "session_revoked", "logout"} <= types
        sess_rows = (
            db.execute(select(AuthSession).where(AuthSession.user_id == user_id)).scalars().all()
        )
        assert sess_rows
        for row in rows:
            text = f"{row.ip_address} {row.user_agent} {row.event_type}"
            assert password not in text


def test_realtime_quote_alert_event_and_cooldown():
    from sqlalchemy import select

    from app.db.models import AlertEvent, AlertRule, SecurityMaster
    from app.db.session import session_scope
    from app.services.notifications import reset_alert_notification_cooldown
    from app.services.realtime_quotes import (
        LatestQuote,
        evaluate_realtime_quote_alerts,
        reset_realtime_alert_cooldown,
    )
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    reset_realtime_alert_cooldown()
    reset_alert_notification_cooldown()
    with session_scope() as db:
        sec = (
            db.execute(select(SecurityMaster).where(SecurityMaster.code == "600000"))
            .scalars()
            .first()
        )
        assert sec is not None
        rule = AlertRule(
            name=f"实时上破-{datetime.now(UTC).timestamp()}",
            security_id=sec.security_id,
            rule_type="PRICE_ABOVE",
            params={"threshold": 1.0},
            enabled=True,
            cooldown_minutes=30,
        )
        db.add(rule)
        db.flush()
        rule_id = rule.id
    quote = LatestQuote(
        symbol="600000.SH",
        code="600000",
        exchange="SH",
        name="浦发银行",
        price=12.5,
        change_pct=3.2,
        volume=100,
        timestamp="2026-12-24T10:00:00+08:00",
        source="tencent",
    )
    moment = datetime(2026, 12, 24, 2, 0, tzinfo=UTC)
    assert evaluate_realtime_quote_alerts([quote], now=moment) >= 1
    assert evaluate_realtime_quote_alerts([quote], now=moment) == 0
    with session_scope() as db:
        events = db.execute(select(AlertEvent).where(AlertEvent.rule_id == rule_id)).scalars().all()
        assert len(events) == 1
        assert "实时价格上破" in events[0].message
        assert events[0].evidence_refs[0]["table"] == "market_quotes_realtime"
        rule_obj = db.get(AlertRule, rule_id)
        if rule_obj is not None:
            db.delete(rule_obj)
            db.commit()


def test_auto_sync_telegram_summary_uses_injected_transport(monkeypatch):
    from app.core.config import get_settings
    from app.services import notifications
    from app.services.auto_sync import run_daily_sync_pipeline
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "chat-456")
    get_settings.cache_clear()
    sent: list[str] = []

    def fake_send(text: str, *, transport=None) -> notifications.NotificationDelivery:  # noqa: ANN001
        sent.append(text)
        return notifications.NotificationDelivery(sent=True)

    monkeypatch.setattr(notifications, "send_telegram_text", fake_send)
    outcome = run_daily_sync_pipeline("manual")
    assert outcome.status == "success"
    assert sent and "盘后同步" in sent[0]
    monkeypatch.delenv("NOTIFY_TELEGRAM_ENABLED", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
