"""A01 diagnostics domain + API tests (TTL cache, dry-run, throttled maintenance)."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text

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
def _reset_diagnostics_state():
    from app.services.diagnostics import reset_maintenance_throttle, reset_table_counts_cache

    reset_table_counts_cache()
    reset_maintenance_throttle()
    yield
    reset_table_counts_cache()
    reset_maintenance_throttle()


def test_ttl_cache_hit_expiry_and_force_refresh(monkeypatch):
    from app.db.session import session_scope
    from app.services import diagnostics

    with session_scope() as session:
        first = diagnostics.get_cached_table_counts(session, ("system_runtime_events",))
        # Insert a new event -> cached value should remain stale until TTL expires / force_refresh.
        diagnostics.record_runtime_event("cache_probe", message="probe")
        cached = diagnostics.get_cached_table_counts(session, ("system_runtime_events",))
        assert cached == first
        fresh = diagnostics.get_cached_table_counts(
            session, ("system_runtime_events",), force_refresh=True
        )
        assert fresh["system_runtime_events"] == first["system_runtime_events"] + 1
        # Simulate TTL expiry by backdating cache timestamp.
        diagnostics._counts_cache["at"] = 0.0  # noqa: SLF001 - test hook
        expired = diagnostics.get_cached_table_counts(session, ("system_runtime_events",))
        assert expired == fresh


def test_dry_run_preview_without_deletion_and_throttling():
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.models import AlertCooldown, SystemRuntimeEvent
    from app.db.session import session_scope
    from app.main import app
    from app.services.diagnostics import MAINTENANCE_LOCK_KEY, run_lightweight_maintenance

    with session_scope() as session:
        session.add(
            SystemRuntimeEvent(
                event_type="old",
                severity="info",
                source="test",
                message="old",
                payload={},
                created_at=datetime.now(UTC) - timedelta(days=45),
            )
        )
        session.add(
            AlertCooldown(
                alert_key="expired|test", expires_at=datetime.now(UTC) - timedelta(hours=1)
            )
        )

    client = TestClient(app)
    preview = client.post("/api/v1/system/diagnostics/cleanup", params={"dry_run": True})
    assert preview.status_code == 200, preview.text
    pbody = preview.json()
    assert pbody["status"] == "dry_run"
    assert pbody["old_events_removed"] >= 1
    assert pbody["expired_cooldowns_removed"] >= 1

    # dry_run must not delete anything.
    with session_scope() as session:
        old_left = (
            session.execute(
                select(SystemRuntimeEvent).where(SystemRuntimeEvent.event_type == "old")
            )
            .scalars()
            .all()
        )
    assert len(old_left) == 1

    # First real cleanup succeeds and sets throttle; second call (default) is skipped.
    first = client.post("/api/v1/system/diagnostics/cleanup")
    assert first.status_code == 200
    assert first.json()["status"] == "success"
    second = client.post("/api/v1/system/diagnostics/cleanup")
    assert second.status_code == 200
    assert second.json()["status"] == "skipped"
    assert second.json()["reason"] == "throttled"
    assert second.json()["old_events_removed"] == 0

    # Advisory-lock held -> skipped with reason advisory_lock_held.
    from app.db.session import get_engine

    with get_engine().connect() as lock_conn:
        acquired = lock_conn.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": MAINTENANCE_LOCK_KEY}
        ).scalar()
        lock_conn.commit()
        assert acquired
        try:
            with session_scope() as session:
                outcome = run_lightweight_maintenance(session, dry_run=True, force=True)
            assert outcome["status"] == "skipped"
            assert outcome["reason"] == "advisory_lock_held"
        finally:
            lock_conn.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": MAINTENANCE_LOCK_KEY}
            )
            lock_conn.commit()
