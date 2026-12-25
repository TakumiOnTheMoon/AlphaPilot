"""F01 data-quality domain + API tests (hook, summary_counts, 5 checks)."""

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


def test_quality_audit_summary_counts():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    resp = client.post("/api/v1/research/data-quality/audit", json={"limit": 5})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "summary_counts" in body
    assert set(body["summary_counts"]).issubset({"info", "warning", "critical"})
    assert sum(body["summary_counts"].values()) == body["total_issues"]

    latest = client.get("/api/v1/research/data-quality/audit/latest")
    assert latest.status_code == 200, latest.text
    lbody = latest.json()
    assert "summary_counts" in lbody
    assert sum(lbody["summary_counts"].values()) == lbody["total_issues"]


def test_post_sync_quality_hook_writes_event_and_never_raises():
    from sqlalchemy import select

    from app.db.models import SystemRuntimeEvent
    from app.db.session import session_scope
    from app.services.quality_audit_hook import run_post_sync_quality_audit
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    summary = run_post_sync_quality_audit(None, limit=3)  # type: ignore[arg-type]
    # When session is None the hook swallows the error and returns status=failed.
    assert summary["status"] == "failed"

    with session_scope() as session:
        summary = run_post_sync_quality_audit(session, limit=3)
        assert "audited_symbols" in summary
        assert summary["audited_symbols"] == 3
        events = list(
            session.execute(
                select(SystemRuntimeEvent)
                .where(SystemRuntimeEvent.source == "auto_sync_quality_hook")
                .order_by(SystemRuntimeEvent.id.desc())
                .limit(5)
            ).scalars()
        )
    assert events and events[0].event_type == "data_quality_audit"
