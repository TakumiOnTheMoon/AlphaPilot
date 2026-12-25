"""Phase X PostgreSQL integration: batch analytics snapshot refresh + tracking."""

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


def test_batch_dry_run_returns_targets_without_writes():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 5}).json()["items"]
    ids = [i["security_id"] for i in items[:2]]

    before = client.get(f"/api/v1/research/{ids[0]}/analytics/history").json()["total"]
    resp = client.post(
        "/api/v1/research/snapshots/batch",
        json={"symbols": ids, "dry_run": True},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "dry_run"
    assert body["dry_run"] is True
    assert body["lock_acquired"] is True
    assert body["targets"] == ids
    assert body["succeeded"] == 0
    # dry_run must not write snapshot rows (history count unchanged).
    after = client.get(f"/api/v1/research/{ids[0]}/analytics/history").json()["total"]
    assert after == before


def test_batch_partial_fault_tolerance_and_job_record():
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.models import SyncJobRun
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 5}).json()["items"]
    good_id = items[0]["security_id"]

    # Mix one valid symbol and one nonexistent id -> partial success.
    resp = client.post(
        "/api/v1/research/snapshots/batch",
        json={"symbols": [good_id, 999999]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "partial"
    assert body["succeeded"] == 1
    assert body["failed"] == 1
    assert any(e["symbol"] == 999999 for e in body["errors"])
    assert body["run_id"] is not None

    with session_scope() as session:
        run = session.execute(
            select(SyncJobRun).where(SyncJobRun.id == body["run_id"])
        ).scalar_one()
        assert run.job_name == "analytics_snapshot_batch"
        assert run.status == "partial"
        assert run.records_added == 1
        assert run.details_json.get("succeeded") == 1

    # Status endpoint returns the latest batch summary.
    status = client.get("/api/v1/research/snapshots/batch/status")
    assert status.status_code == 200, status.text
    sbody = status.json()
    assert sbody["has_run"] is True
    assert sbody["status"] == "partial"


def test_batch_skipped_when_advisory_lock_held():
    from fastapi.testclient import TestClient
    from sqlalchemy import select, text

    from app.db.models import SyncJobRun
    from app.db.session import get_engine, session_scope
    from app.main import app
    from app.services.snapshot_batch import SNAPSHOT_BATCH_LOCK_KEY
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 5}).json()["items"]
    good_id = items[0]["security_id"]

    # Hold the advisory lock on a dedicated connection to simulate a concurrent run.
    with get_engine().connect() as lock_conn:
        acquired = lock_conn.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
        ).scalar()
        lock_conn.commit()
        assert acquired is True
        try:
            resp = client.post(
                "/api/v1/research/snapshots/batch",
                json={"symbols": [good_id]},
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["status"] == "skipped"
            assert body["lock_acquired"] is False
            assert body["run_id"] is not None
            with session_scope() as session:
                run = session.execute(
                    select(SyncJobRun).where(SyncJobRun.id == body["run_id"])
                ).scalar_one()
                assert run.status == "skipped"
                assert run.details_json.get("reason") == "advisory_lock_held"
        finally:
            lock_conn.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
            )
            lock_conn.commit()
