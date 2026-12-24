"""Phase U Stage 4/5 PostgreSQL API tests: CSV exports, combine and heatmap endpoints."""

from __future__ import annotations

import csv
import io
import os
from uuid import uuid4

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


def test_export_csv_formula_safety_and_backtest_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    securities = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec = securities[0]
    acc = client.post(
        "/api/v1/accounts",
        json={"name": f"export-{uuid4().hex[:8]}", "currency": "CNY"},
    )
    assert acc.status_code == 201, acc.text
    account_id = acc.json()["id"]

    tx = client.post(
        "/api/v1/ledger/transactions",
        json={
            "account_id": account_id,
            "security_id": sec["security_id"],
            "tx_type": "BUY",
            "quantity": 100,
            "price": 10.0,
            "fee": 5.0,
            "note": "=SUM(A1:A2)",
        },
    )
    assert tx.status_code == 201, tx.text

    ledger = client.get("/api/v1/export/ledger.csv", params={"account_id": account_id})
    assert ledger.status_code == 200, ledger.text
    assert ledger.headers["content-type"].startswith("text/csv")
    assert "attachment" in ledger.headers.get("content-disposition", "")
    rows = list(csv.reader(io.StringIO(ledger.text)))
    assert rows[0][0] == "id" and "note" in rows[0]
    note_idx = rows[0].index("note")
    assert rows[1][note_idx] == "'=SUM(A1:A2)"  # formula injection escaped

    add = client.post(
        "/api/v1/watchlists/items",
        json={
            "security_id": sec["security_id"],
            "note": "+cmd|' /C calc'!A0",
            "tags": ["核心"],
        },
    )
    assert add.status_code in (200, 201), add.text
    watch = client.get("/api/v1/export/watchlist.csv")
    assert watch.status_code == 200, watch.text
    wrows = list(csv.reader(io.StringIO(watch.text)))
    assert "tags" in wrows[0] and "note" in wrows[0]
    note_idx = wrows[0].index("note")
    assert any(row[note_idx].startswith("'+cmd") for row in wrows[1:])

    run = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec["security_id"],
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
        },
    )
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]
    bt = client.get(f"/api/v1/export/backtest/{run_id}.csv")
    assert bt.status_code == 200, bt.text
    brows = list(csv.reader(io.StringIO(bt.text)))
    assert brows[0][0] == "run_id" and "row_type" in brows[0]
    row_types = {row[brows[0].index("row_type")] for row in brows[1:]}
    assert "equity" in row_types
    missing = client.get("/api/v1/export/backtest/99999999.csv")
    assert missing.status_code == 404


def test_backtest_combine_and_param_heatmap_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"]
    assert items
    sec_id = items[0]["security_id"]
    r1 = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
        },
    )
    assert r1.status_code == 201, r1.text
    r2 = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_id,
            "strategy": "MOMENTUM",
            "params": {"lookback_window": 10, "threshold_pct": 1.5},
        },
    )
    assert r2.status_code == 201, r2.text
    id1, id2 = r1.json()["id"], r2.json()["id"]

    combine = client.post(
        "/api/v1/backtest/portfolio-combine",
        json={
            "items": [
                {"run_id": id1, "weight": 1},
                {"run_id": id2, "weight": 3},
            ]
        },
    )
    assert combine.status_code == 200, combine.text
    body = combine.json()
    assert body["run_ids"] == [id1, id2]
    assert body["weights"][str(id1)] == pytest.approx(0.25)
    assert body["weights"][str(id2)] == pytest.approx(0.75)
    assert body["equity_curve"]
    assert body["metrics"]["bar_count"] >= 2
    assert len(body["correlation"]["matrix"]) == 2
    assert body["correlation"]["matrix"][0][0] == 1.0
    assert "不构成投资建议" in body["notice"]

    bad_combine = client.post(
        "/api/v1/backtest/portfolio-combine",
        json={"items": [{"run_id": id1, "weight": 1}, {"run_id": id2, "weight": 1}]},
    )
    assert bad_combine.status_code == 200
    dup = client.post(
        "/api/v1/backtest/portfolio-combine",
        json={"items": [{"run_id": id1, "weight": 1}, {"run_id": id1, "weight": 1}]},
    )
    assert dup.status_code == 422

    heat = client.post(
        "/api/v1/backtest/param-heatmap",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "x_param": "fast_window",
            "x_values": [3, 5],
            "y_param": "slow_window",
            "y_values": [10, 20],
            "metric": "sharpe",
        },
    )
    assert heat.status_code == 200, heat.text
    hbody = heat.json()
    assert hbody["evaluated_count"] == 4
    assert len(hbody["cells"]) == 4
    assert hbody["metric_key"] == "sharpe_ratio"
    assert hbody["plateau_analysis"]["quality"] in {"plateau", "isolated_peak"}

    too_big = client.post(
        "/api/v1/backtest/param-heatmap",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "x_param": "fast_window",
            "x_values": [2, 3, 4, 5, 6, 7, 8],
            "y_param": "slow_window",
            "y_values": [10, 20],
        },
    )
    assert too_big.status_code == 422
