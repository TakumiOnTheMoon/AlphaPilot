"""A02 diagnostics pagination APIs and event payload bounds tests."""

from __future__ import annotations

import os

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


def test_jobs_and_events_pagination_and_filters():
    from fastapi.testclient import TestClient

    from app.db.session import session_scope
    from app.main import app
    from app.services.diagnostics import record_runtime_event

    for i in range(5):
        assert record_runtime_event(
            "probe_event",
            message=f"event {i}",
            severity="warning" if i < 3 else "info",
            source="unit",
        )
    with session_scope() as session:
        from datetime import UTC, datetime

        from app.db.models import SyncJobRun

        session.add(
            SyncJobRun(
                job_name="daily_sync_pipeline",
                trigger_type="manual",
                status="failed",
                started_at=datetime.now(UTC),
                details_json={},
            )
        )
    client = TestClient(app)
    jobs = client.get(
        "/api/v1/system/diagnostics/jobs",
        params={"job_name": "daily_sync_pipeline", "status": "failed", "limit": 10},
    )
    assert jobs.status_code == 200, jobs.text
    jbody = jobs.json()
    assert jbody["total"] >= 1
    assert all(j["status"] == "failed" for j in jbody["items"])

    ev1 = client.get(
        "/api/v1/system/diagnostics/events",
        params={"severity": "warning", "source": "unit", "limit": 2, "offset": 0},
    )
    assert ev1.status_code == 200, ev1.text
    b1 = ev1.json()
    assert b1["total"] == 3
    assert len(b1["items"]) == 2
    assert b1["next_offset"] == 2
    assert all(e["severity"] == "warning" for e in b1["items"])
    ev2 = client.get(
        "/api/v1/system/diagnostics/events",
        params={"severity": "warning", "source": "unit", "limit": 2, "offset": 2},
    )
    assert ev2.status_code == 200
    b2 = ev2.json()
    assert len(b2["items"]) == 1
    assert b2["next_offset"] is None
    assert {e["id"] for e in b1["items"]}.isdisjoint({e["id"] for e in b2["items"]})

    # event_type filter
    ev3 = client.get(
        "/api/v1/system/diagnostics/events",
        params={"event_type": "probe_event", "limit": 20},
    )
    assert ev3.status_code == 200
    assert ev3.json()["total"] >= 5


def test_event_bounds_and_auth():
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.db.models import SystemRuntimeEvent
    from app.db.session import session_scope
    from app.main import app
    from app.services.diagnostics import MAX_EVENT_MESSAGE_CHARS, record_runtime_event

    big_msg = "x" * 5000
    big_payload = {"blob": "y" * 50000}
    assert record_runtime_event("bounded", message=big_msg, payload=big_payload)
    with session_scope() as session:
        row = session.execute(
            select(SystemRuntimeEvent)
            .where(SystemRuntimeEvent.event_type == "bounded")
            .order_by(SystemRuntimeEvent.id.desc())
            .limit(1)
        ).scalar_one()
        assert len(row.message) == MAX_EVENT_MESSAGE_CHARS
        assert row.payload.get("truncated") is True

    import os

    from fastapi.testclient import TestClient

    os.environ["AUTH_REQUIRED"] = "true"
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        assert client.get("/api/v1/system/diagnostics/jobs").status_code == 401
        assert client.get("/api/v1/system/diagnostics/events").status_code == 401
    finally:
        os.environ.pop("AUTH_REQUIRED", None)
        get_settings.cache_clear()
