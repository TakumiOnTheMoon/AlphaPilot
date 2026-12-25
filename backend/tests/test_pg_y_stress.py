"""Phase Y PostgreSQL integration: stress-test API (single symbol)."""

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


def test_stress_test_api_and_csv():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec_id = next(i["security_id"] for i in items if i["security_type"] == "stock")

    resp = client.post(
        "/api/v1/research/risk/stress-test",
        json={"security_id": sec_id, "window": 60},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["scenarios"]) == 4
    names = {s["scenario"] for s in body["scenarios"]}
    assert names == {
        "equity_crash_20",
        "vol_spike_2x",
        "correlation_to_one",
        "liquidity_slippage",
    }
    for s in body["scenarios"]:
        assert "before" in s and "after" in s
    assert isinstance(body["top_drawdowns"], list)
    assert len(body["top_drawdowns"]) <= 5
    assert body["security_id"] == sec_id

    csv_resp = client.post(
        "/api/v1/research/risk/stress-test/export.csv",
        json={"security_id": sec_id},
    )
    assert csv_resp.status_code == 200, csv_resp.text
    text = csv_resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    assert text.lstrip("\ufeff").splitlines()[0].startswith("scenario,label,metric,before,after")

    # Unknown security -> 404.
    missing = client.post("/api/v1/research/risk/stress-test", json={"security_id": 999999})
    assert missing.status_code == 404
