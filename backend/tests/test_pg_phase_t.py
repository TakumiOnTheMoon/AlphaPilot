"""Phase T PostgreSQL integration: migration 0017, auto-sync lock/retry/status APIs."""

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


def test_migration_0017_roundtrip():
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0016_watchlist_tags")
    assert "sync_job_runs" not in inspect(get_engine()).get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "sync_job_runs" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("sync_job_runs")}
    assert {
        "id",
        "job_name",
        "trigger_type",
        "status",
        "started_at",
        "finished_at",
        "duration_ms",
        "records_added",
        "records_updated",
        "error_message",
        "details_json",
    } <= cols
    indexes = {idx["name"] for idx in insp.get_indexes("sync_job_runs")}
    assert "ix_sync_job_runs_started_at" in indexes
    assert "ix_sync_job_runs_status" in indexes


def test_auto_sync_manual_api_status_and_lock_skip():
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.db.models import LedgerTransaction, SyncJobRun
    from app.db.session import get_engine, session_scope
    from app.main import app
    from app.services.auto_sync import ADVISORY_LOCK_KEY
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    with session_scope() as session:
        tx_before = session.query(LedgerTransaction).count()

    run = client.post("/api/v1/system/auto-sync/run")
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["status"] == "success"
    assert body["run"]["trigger_type"] == "manual"
    assert body["run"]["status"] == "success"
    assert body["run"]["details_json"]["bars"]["status"] == "skipped_mock"
    assert "alerts" in body["run"]["details_json"]
    assert body["run"]["details_json"]["digest"]["status"] == "success"

    status = client.get("/api/v1/system/sync-status")
    assert status.status_code == 200, status.text
    st = status.json()
    assert st["enabled"] is False
    assert st["timezone"] == "Asia/Shanghai"
    assert st["cron"] == "35 15 * * 1-5"
    assert st["retry_max"] == 2
    assert st["next_run_at"] is None
    assert st["realtime_quotes_mode"] == "disabled"
    assert st["last_status"] == "success"
    assert st["history"]
    assert st["history"][0]["id"] == body["run"]["id"]

    with get_engine().connect() as conn:
        acquired = conn.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": ADVISORY_LOCK_KEY}
        ).scalar()
        conn.commit()
        assert acquired is True
        try:
            skipped = client.post("/api/v1/system/auto-sync/run")
            assert skipped.status_code == 200, skipped.text
            assert skipped.json()["status"] == "skipped"
            assert skipped.json()["run"]["status"] == "skipped"
            assert skipped.json()["run"]["details_json"]["reason"] == "advisory_lock_held"
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": ADVISORY_LOCK_KEY})
            conn.commit()

    with session_scope() as session:
        assert session.query(SyncJobRun).filter(SyncJobRun.status == "skipped").count() >= 1
        assert session.query(LedgerTransaction).count() == tx_before


def test_auto_sync_retry_failure_records_failed_row():
    from app.db.models import SyncJobRun
    from app.db.session import session_scope
    from app.services.auto_sync import run_daily_sync_pipeline

    calls = {"n": 0}

    def always_fail(session, started, trigger_type):  # noqa: ANN001
        calls["n"] += 1
        raise RuntimeError("synthetic pipeline failure")

    outcome = run_daily_sync_pipeline(
        "manual",
        step_fn=always_fail,
        retry_max=1,
        sleep_fn=lambda _seconds: None,
    )
    assert outcome.status == "failed"
    assert outcome.attempts == 2
    assert calls["n"] == 2
    assert "synthetic pipeline failure" in (outcome.error_message or "")
    with session_scope() as session:
        row = session.get(SyncJobRun, outcome.run_id)
        assert row is not None
        assert row.status == "failed"
        assert row.records_added == 0
        assert "synthetic pipeline failure" in (row.error_message or "")
        assert row.details_json == {"attempts": 2}


def test_sync_now_dispatches_pipeline_when_auto_sync_enabled(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    monkeypatch.setenv("AUTO_SYNC_ENABLED", "true")
    get_settings.cache_clear()
    client = TestClient(app)
    resp = client.post("/api/v1/system/sync-now")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["sync"]["provider"] == "pipeline"
    assert payload["sync"]["status"] == "success"
    assert "盘后同步流水线完成" in payload["message"]
    status = client.get("/api/v1/system/sync-status").json()
    assert status["enabled"] is True
    assert status["next_run_at"] is not None
