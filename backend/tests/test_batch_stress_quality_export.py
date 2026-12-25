"""F03 batch stress comparison and quality-audit CSV export integration tests."""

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


def test_batch_stress_partial_failure_and_limit():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items[:2]]

    resp = client.post(
        "/api/v1/research/risk/stress-test/batch",
        json={"symbols": ids + [999999], "scenario": ["equity_crash_20"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["requested"] == 3
    assert body["succeeded"] == 2
    assert body["failed"] == 1
    assert any(e["security_id"] == 999999 for e in body["errors"])
    for row in body["rows"]:
        assert len(row["scenarios"]) == 1
        assert row["scenarios"][0]["scenario"] == "equity_crash_20"
        assert "after" in row["scenarios"][0]

    # >20 symbols rejected by schema validation
    too_many = client.post(
        "/api/v1/research/risk/stress-test/batch",
        json={"symbols": list(range(1, 23))},
    )
    assert too_many.status_code == 422


def test_quality_audit_csv_export_and_404():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    client = TestClient(app)
    # No audit report -> 404
    missing = client.get("/api/v1/research/data-quality/audit/latest/export.csv")
    assert missing.status_code == 404

    seed_mock_data()
    ran = client.post("/api/v1/research/data-quality/audit", json={"limit": 5})
    assert ran.status_code == 200, ran.text
    resp = client.get("/api/v1/research/data-quality/audit/latest/export.csv")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    text = resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = text.lstrip("\ufeff").splitlines()
    assert lines[0] == "symbol,code,name,trade_date,issue_code,severity,fix_code,message,detail"
