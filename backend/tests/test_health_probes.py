"""A05 health probes: liveness (no DB), readiness (200/503), structured error codes."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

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


def test_health_live_and_ready(monkeypatch):
    from app.api import routes
    from app.main import app

    client = TestClient(app)
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "ok"}
    # Legacy endpoints remain compatible
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200

    ready = client.get("/health/ready")
    assert ready.status_code == 200, ready.text
    assert ready.json()["status"] == "ok"
    assert ready.json()["alembic_revision"] == "0022_request_metrics_and_alerts"

    # Simulate DB failure -> 503 with short reason, no DSN / stack leak.
    def _broken_engine():
        raise RuntimeError("postgresql+psycopg://secret:pass@host/db")

    monkeypatch.setattr(routes, "get_engine", _broken_engine)
    degraded = client.get("/health/ready")
    assert degraded.status_code == 503
    body = degraded.json()
    assert body["code"] == "DB_UNAVAILABLE"
    assert body["detail"] == "database unavailable"
    assert "secret" not in degraded.text
    assert "Traceback" not in degraded.text
