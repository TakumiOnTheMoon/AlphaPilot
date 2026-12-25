"""Phase Y PostgreSQL integration: diagnostics summary, event write tolerance, cleanup."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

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


def test_record_runtime_event_never_raises_on_failure():
    from app.services.diagnostics import record_runtime_event

    def _bad_factory():  # noqa: ANN202 - intentional failure to test tolerance
        raise RuntimeError("db down")

    # Must swallow the failure and return False (never propagate).
    assert record_runtime_event("x", message="m", session_factory=_bad_factory) is False


def test_diagnostics_summary_and_cleanup():
    from fastapi.testclient import TestClient

    from app.db.session import session_scope
    from app.main import app

    client = TestClient(app)

    # Write one fresh + one long-expired runtime event via the real service.
    from app.db.models import SystemRuntimeEvent
    from app.services.diagnostics import record_runtime_event

    assert record_runtime_event("test_event", message="hello", severity="warning", source="unit")
    with session_scope() as session:
        old = SystemRuntimeEvent(
            event_type="test_old",
            severity="error",
            source="unit",
            message="old event",
            payload={},
            created_at=datetime.now(UTC) - timedelta(days=400),
        )
        session.add(old)

    summary = client.get("/api/v1/system/diagnostics/summary")
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["alembic_revision"] is not None
    assert body["alembic_head"] == body["alembic_revision"]
    assert body["app_version"]
    assert body["db_reachable"] is True
    assert body["db_latency_ms"] is not None
    tables = {t["table"] for t in body["table_counts"]}
    assert "system_runtime_events" in tables
    assert "alert_cooldowns" in tables
    assert "sync_job_runs" in tables
    assert body["cooldown_backend"] in ("memory", "db")
    assert body["sync_24h"]["window"] == "24h"
    assert body["sync_7d"]["window"] == "7d"

    # Severity filter works.
    filtered = client.get("/api/v1/system/diagnostics/summary", params={"severity": "warning"})
    assert filtered.status_code == 200
    assert all(e["severity"] == "warning" for e in filtered.json()["recent_events"])

    # Cleanup removes the 400-day-old event but not the fresh one.
    cleanup = client.post("/api/v1/system/diagnostics/cleanup", params={"retention_days": 30})
    assert cleanup.status_code == 200, cleanup.text
    cbody = cleanup.json()
    assert cbody["old_events_removed"] >= 1

    from sqlalchemy import select

    with session_scope() as session:
        old_left = (
            session.execute(
                select(SystemRuntimeEvent).where(SystemRuntimeEvent.event_type == "test_old")
            )
            .scalars()
            .all()
        )
        fresh_left = (
            session.execute(
                select(SystemRuntimeEvent).where(SystemRuntimeEvent.event_type == "test_event")
            )
            .scalars()
            .all()
        )
    assert len(old_left) == 0
    assert len(fresh_left) >= 1


def test_diagnostics_requires_auth_when_enabled(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        resp = client.get("/api/v1/system/diagnostics/summary")
        assert resp.status_code == 401
    finally:
        get_settings.cache_clear()
