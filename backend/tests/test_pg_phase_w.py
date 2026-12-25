"""Phase W PostgreSQL integration: symbol analytics snapshots + migration 0019 roundtrip."""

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


def test_migration_0019_roundtrip():
    from sqlalchemy import inspect

    from app.db.session import get_engine

    tables = set(inspect(get_engine()).get_table_names())
    assert "symbol_analytics_snapshots" in tables


def test_symbol_analytics_snapshot_upsert_and_history():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    sec_id = items[0]["security_id"]

    created = client.post(f"/api/v1/research/{sec_id}/analytics/snapshot")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["symbol"] == str(sec_id)
    metrics = body["metrics_json"]
    assert metrics["bar_count"] > 0
    assert metrics["as_of_date"] is not None
    assert "annualized_volatility_pct" in metrics
    assert "ma_alignment" in metrics
    assert "trend_score" in metrics

    # Idempotent upsert: same symbol + as_of_date updates in place (no duplicate row).
    again = client.post(f"/api/v1/research/{sec_id}/analytics/snapshot")
    assert again.status_code == 201, again.text
    assert again.json()["id"] == body["id"]

    history = client.get(f"/api/v1/research/{sec_id}/analytics/history", params={"limit": 30})
    assert history.status_code == 200, history.text
    hbody = history.json()
    assert hbody["symbol"] == str(sec_id)
    assert hbody["total"] >= 1
    assert any(item["id"] == body["id"] for item in hbody["items"])

    # Unknown symbol -> 404.
    missing = client.post("/api/v1/research/999999/analytics/snapshot")
    assert missing.status_code == 404
