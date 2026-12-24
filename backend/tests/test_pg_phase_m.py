"""Phase M PostgreSQL integration: migration 0009, CSV import preview/commit, attribution."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import inspect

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

HEADER = "trade_date,code,side,quantity,price,commission,stamp_tax,transfer_fee,note"


def test_migration_0009_roundtrip():
    """0009_ledger_csv_import must add/drop source + external_ref cleanly on PostgreSQL."""
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0008_market_sync_runs")
    insp = inspect(get_engine())
    cols = {c["name"] for c in insp.get_columns("ledger_transactions")}
    assert "source" not in cols
    assert "external_ref" not in cols

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    cols = {c["name"] for c in insp.get_columns("ledger_transactions")}
    assert {"source", "external_ref"} <= cols
    indexes = {ix["name"] for ix in insp.get_indexes("ledger_transactions")}
    assert "ix_ledger_transactions_external_ref" in indexes


def _new_account(client) -> int:
    r = client.post(
        "/api/v1/accounts",
        json={"name": f"CSV导入账户-{uuid4().hex[:8]}", "currency": "CNY"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _csv(rows: list[str]) -> str:
    return HEADER + "\n" + "\n".join(rows) + "\n"


def test_preview_is_read_only_and_classifies_rows():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    account_id = _new_account(client)

    text = _csv(
        [
            f"2026-01-10,600000,BUY,100,10,5,0,0,{uuid4().hex[:6]}",
            "2026-13-40,600000,BUY,100,10,0,0,0,bad",
            "2026-01-10,600000,HOLD,100,10,0,0,0,badside",
        ]
    )
    r = client.post(
        "/api/v1/portfolio/import/preview",
        json={"csv_text": text, "account_id": account_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["valid_count"] == 1
    assert body["error_count"] == 2
    assert body["affected_security_count"] == 1
    assert body["valid_rows"][0]["code"] == "600000"
    assert body["valid_rows"][0]["import_hash"].startswith("csv:")

    # Preview must NOT write to the ledger.
    txs = client.get("/api/v1/ledger/transactions", params={"account_id": account_id}).json()
    assert txs["total"] == 0


def test_commit_inserts_once_and_dedups_on_repeat():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    account_id = _new_account(client)

    text = _csv(
        [
            f"2026-01-10,600000,BUY,100,10,5,0,0,{uuid4().hex[:6]}",
            f"2026-01-11,600000,SELL,40,15,2,3,1,{uuid4().hex[:6]}",
        ]
    )
    first = client.post(
        "/api/v1/portfolio/import/commit",
        json={"csv_text": text, "account_id": account_id},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["inserted_count"] == 2
    assert body["skipped_duplicate_count"] == 0
    assert len(body["inserted_ids"]) == 2

    # Re-uploading the identical CSV must skip every row (idempotent, no double counting).
    second = client.post(
        "/api/v1/portfolio/import/commit",
        json={"csv_text": text, "account_id": account_id},
    )
    assert second.status_code == 200, second.text
    assert second.json()["inserted_count"] == 0
    assert second.json()["skipped_duplicate_count"] == 2

    txs = client.get("/api/v1/ledger/transactions", params={"account_id": account_id}).json()
    assert txs["total"] == 2


def test_commit_rolls_back_on_failure(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import portfolio as portfolio_api
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    account_id = _new_account(client)

    text = _csv([f"2026-01-10,600000,BUY,100,10,5,0,0,{uuid4().hex[:6]}"])

    calls = {"n": 0}

    def boom(*_args, **_kwargs):
        calls["n"] += 1
        raise RuntimeError("simulated DB failure")

    monkeypatch.setattr(portfolio_api, "compute_import_hash", boom)
    r = client.post(
        "/api/v1/portfolio/import/commit",
        json={"csv_text": text, "account_id": account_id},
    )
    assert r.status_code == 500
    assert r.json()["detail"]["error"]["code"] == "csv_commit_failed"
    assert calls["n"] >= 1

    txs = client.get("/api/v1/ledger/transactions", params={"account_id": account_id}).json()
    assert txs["total"] == 0


def test_attribution_endpoint_returns_board_weights_and_rankings():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    account_id = _new_account(client)

    # Import a BUY so there is a derived position to attribute.
    text = _csv([f"2026-01-10,600000,BUY,100,10,5,0,0,{uuid4().hex[:6]}"])
    commit = client.post(
        "/api/v1/portfolio/import/commit",
        json={"csv_text": text, "account_id": account_id},
    )
    assert commit.status_code == 200, commit.text

    r = client.get("/api/v1/portfolio/attribution", params={"account_id": account_id})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_source"] == "mock"
    assert body["total_cost"] == pytest.approx(1005.0)
    assert len(body["items"]) == 1
    assert body["items"][0]["code"] == "600000"
    assert body["items"][0]["board_type"] == "MAIN"
    assert body["board_weights"]
    assert body["board_weights"][0]["board_type"] == "MAIN"
    assert body["total_fees"] == pytest.approx(5.0)


def test_csv_dividend_split_and_benchmark_attribution():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    account_id = _new_account(client)

    text = _csv(
        [
            f"2026-01-10,600000,BUY,100,10,5,0,0,{uuid4().hex[:6]}",
            f"2026-01-12,600000,DIVIDEND,100,0.5,0,0,0,{uuid4().hex[:6]}",
            f"2026-01-13,600000,SPLIT,0.3,0,0,0,0,{uuid4().hex[:6]}",
        ]
    )
    commit = client.post(
        "/api/v1/portfolio/import/commit",
        json={"csv_text": text, "account_id": account_id},
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["inserted_count"] == 3

    r = client.get("/api/v1/portfolio/attribution", params={"account_id": account_id})
    assert r.status_code == 200, r.text
    body = r.json()
    item = body["items"][0]
    assert item["code"] == "600000"
    assert item["quantity"] == pytest.approx(130.0)  # 100 * (1 + 0.3) bonus shares
    assert item["dividends"] == pytest.approx(50.0)  # 100 * 0.5 cash dividend
    assert body["dividends"] == pytest.approx(50.0)
    assert body["industry_weights"]
    assert body["industry_weights"][0]["industry"] == "银行"
    bc = body["benchmark_comparison"]
    assert bc is not None
    assert bc["benchmark_code"] == "000001"
    assert bc["benchmark_name"] == "上证指数(MOCK)"
    assert bc["portfolio_total_return_pct"] is not None
    assert bc["benchmark_total_return_pct"] is not None
    assert bc["excess_return_pct"] is not None
    assert bc["portfolio_max_drawdown_pct"] is not None
    assert bc["benchmark_max_drawdown_pct"] is not None
