"""Phase Y PostgreSQL integration: data-quality audit API + latest report."""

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


def test_data_quality_audit_and_latest():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec_id = next(i["security_id"] for i in items if i["security_type"] == "stock")

    resp = client.post(
        "/api/v1/research/data-quality/audit",
        json={"security_ids": [sec_id], "persist": True},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["audited_symbols"] == 1
    assert len(body["reports"]) == 1
    rep = body["reports"][0]
    assert rep["security_id"] == sec_id
    assert rep["bar_count"] > 0
    assert "by_severity" in body
    assert "by_code" in body

    latest = client.get("/api/v1/research/data-quality/audit/latest")
    assert latest.status_code == 200, latest.text
    lbody = latest.json()
    assert lbody["audited_symbols"] == 1
    assert len(lbody["reports"]) == 1
