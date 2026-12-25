"""Phase Y PostgreSQL integration: stateful_event execution model through the API."""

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


def test_stateful_execution_model_end_to_end():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec_id = next(i["security_id"] for i in items if i["security_type"] == "stock")

    resp = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_id,
            "strategy": "turtle_breakout",
            "params": {"entry_window": 5, "exit_window": 3},
            "execution_model": "stateful_event",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["execution_model"] == "stateful_event"
    assert "execution_stats" in body
    assert "simulated_fills" in body
    # Default stateless mode still works and returns backward-compatible fields.
    stateless = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_id,
            "strategy": "turtle_breakout",
            "params": {"entry_window": 5, "exit_window": 3},
        },
    )
    assert stateless.status_code == 201, stateless.text
    assert stateless.json()["execution_model"] == "stateless_target_weight"

    # Fills CSV export (stateful only).
    csv_resp = client.post(
        "/api/v1/backtest/runs/execution-fills.csv",
        json={
            "security_id": sec_id,
            "strategy": "turtle_breakout",
            "params": {"entry_window": 5, "exit_window": 3},
            "execution_model": "stateful_event",
        },
    )
    assert csv_resp.status_code == 200, csv_resp.text
    assert csv_resp.headers["content-type"].startswith("text/csv")
    text = csv_resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    assert text.lstrip("\ufeff").splitlines()[0].startswith("date,side,price,quantity,reason")

    # CSV export rejects stateless mode -> 422.
    bad = client.post(
        "/api/v1/backtest/runs/execution-fills.csv",
        json={
            "security_id": sec_id,
            "strategy": "turtle_breakout",
            "params": {"entry_window": 5, "exit_window": 3},
        },
    )
    assert bad.status_code == 422
