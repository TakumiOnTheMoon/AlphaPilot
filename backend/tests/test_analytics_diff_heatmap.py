"""F05 analytics snapshot diff and heatmap CSV export tests."""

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


def test_compute_snapshot_diff_pure():
    from app.domain.analytics import compute_snapshot_diff

    before = {"trend_score": 10.0, "sharpe_ratio": 0.5, "beta": None}
    after = {"trend_score": 10.4, "sharpe_ratio": 0.62, "beta": 1.1}
    delta = compute_snapshot_diff(before, after)
    assert delta["trend_score"] == pytest.approx(0.4)
    assert delta["sharpe"] == pytest.approx(0.12)
    assert delta["beta"] is None  # one side None -> None
    assert compute_snapshot_diff(None, after)["trend_score"] is None


def test_symbol_analytics_diff_api_and_heatmap_csv():
    from datetime import date

    from fastapi.testclient import TestClient

    from app.db.models import SymbolAnalyticsSnapshot
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    sid = items[0]["security_id"]

    # No snapshots -> has_diff false (no 500)
    empty = client.get(f"/api/v1/research/{sid}/analytics/diff")
    assert empty.status_code == 200, empty.text
    assert empty.json()["has_diff"] is False

    # Insert two synthetic snapshots with distinct dates
    with session_scope() as session:
        session.add(
            SymbolAnalyticsSnapshot(
                symbol=str(sid),
                as_of_date=date(2026, 1, 1),
                metrics_json={"trend_score": 10.0, "sharpe_ratio": 0.5, "beta": None},
                data_source="mock",
            )
        )
        session.add(
            SymbolAnalyticsSnapshot(
                symbol=str(sid),
                as_of_date=date(2026, 1, 2),
                metrics_json={"trend_score": 10.4, "sharpe_ratio": 0.62, "beta": 1.1},
                data_source="mock",
            )
        )
    resp = client.get(f"/api/v1/research/{sid}/analytics/diff")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_diff"] is True
    assert body["from_date"] == "2026-01-01"
    assert body["to_date"] == "2026-01-02"
    assert body["delta"]["trend_score"] == pytest.approx(0.4)
    assert body["delta"]["beta"] is None

    # Heatmap CSV export
    csv_resp = client.post(
        "/api/v1/backtest/heatmap/export.csv",
        json={
            "security_id": sid,
            "strategy": "MA_CROSS",
            "x_param": "fast_window",
            "x_values": [3, 5],
            "y_param": "slow_window",
            "y_values": [10, 20],
        },
    )
    assert csv_resp.status_code == 200, csv_resp.text
    text = csv_resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = text.lstrip("\ufeff").splitlines()
    assert lines[0] == "param_x,param_y,sharpe,total_return,max_drawdown"
    assert len(lines) == 5  # header + 4 cells
