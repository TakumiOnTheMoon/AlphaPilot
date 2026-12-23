"""Phase C PostgreSQL integration tests (migration 0003, idempotency, reversal, positions API)."""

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


def test_migration_0003_roundtrip():
    """0003_portfolio_ledger must upgrade and downgrade cleanly on PostgreSQL."""
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0002_watchlist")
    insp = inspect(get_engine())
    assert "accounts" not in insp.get_table_names()
    assert "ledger_transactions" not in insp.get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    tables = set(insp.get_table_names())
    assert {"accounts", "ledger_transactions"} <= tables
    cols = {c["name"] for c in insp.get_columns("ledger_transactions")}
    assert {
        "id",
        "account_id",
        "security_id",
        "tx_type",
        "quantity",
        "price",
        "fee",
        "tax",
        "other_fee",
        "business_time",
        "captured_at",
        "idempotency_key",
        "reverses_tx_id",
        "note",
        "reason",
        "created_at",
        "updated_at",
    } <= cols
    fks = {fk["name"] for fk in insp.get_foreign_keys("ledger_transactions")}
    assert "fk_ledger_transactions_reverses_tx_id_ledger_transactions" in fks
    uqs = {uq["name"] for uq in insp.get_unique_constraints("ledger_transactions")}
    assert "uq_ledger_transactions_idempotency_key" in uqs


def _create_account(client, name_suffix: str = "") -> int:
    r = client.post(
        "/api/v1/accounts",
        json={"name": f"测试账户-{uuid4().hex[:8]}{name_suffix}", "currency": "CNY"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_accounts_list_create_and_duplicate():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    name = f"重复账户-{uuid4().hex[:8]}"
    first = client.post("/api/v1/accounts", json={"name": name})
    assert first.status_code == 201
    second = client.post("/api/v1/accounts", json={"name": name})
    assert second.status_code == 409
    assert second.json()["detail"]["error"]["code"] == "duplicate_account"
    listed = client.get("/api/v1/accounts")
    assert listed.status_code == 200
    assert any(a["name"] == name for a in listed.json())


def test_transaction_idempotency_and_no_delete():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    acc_id = _create_account(client)
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]
    idem = f"idem-{uuid4().hex}"
    payload = {
        "account_id": acc_id,
        "security_id": sec_id,
        "tx_type": "BUY",
        "quantity": 10,
        "price": 10,
        "fee": 1,
        "idempotency_key": idem,
    }
    first = client.post("/api/v1/ledger/transactions", json=payload)
    assert first.status_code == 201, first.text
    replay = client.post("/api/v1/ledger/transactions", json=payload)
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]

    filtered = client.get(
        "/api/v1/ledger/transactions",
        params={"account_id": acc_id, "security_id": sec_id, "tx_type": "BUY", "limit": 10},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1

    # No physical delete route for ledger facts (ADR-0009).
    assert client.delete(f"/api/v1/ledger/transactions/{first.json()['id']}").status_code == 404


def test_reversal_audit_and_derived_positions_api():
    """Full chain: facts -> reversal -> derived positions with mock valuation."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    acc_id = _create_account(client)
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]

    def post(tx_type: str, **kw):
        payload = {"account_id": acc_id, "tx_type": tx_type}
        if tx_type != "FEE":
            payload["security_id"] = sec_id
        payload.update(kw)
        r = client.post("/api/v1/ledger/transactions", json=payload)
        assert r.status_code == 201, (tx_type, r.text)
        return r.json()

    post("BUY", quantity=100, price=10, fee=5, business_time="2026-01-10T09:30:00Z")
    post("DIVIDEND", quantity=100, price=0.5, tax=5, business_time="2026-01-11T09:30:00Z")
    post("SPLIT", quantity=0.3, business_time="2026-01-12T09:30:00Z")
    post("RIGHTS", quantity=26, price=5, fee=2, business_time="2026-01-13T09:30:00Z")
    sell = post("SELL", quantity=50, price=12, fee=3, business_time="2026-01-14T09:30:00Z")
    post("FEE", fee=20, business_time="2026-01-15T09:30:00Z")
    post("ADJUSTMENT", quantity=10, price=1, business_time="2026-01-16T09:30:00Z")

    res = client.get("/api/v1/portfolio/positions", params={"account_id": acc_id})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["data_source"] == "mock"
    assert body["cost_basis_method"] == "weighted_average"
    assert body["fee_inclusive_cost"] is True
    assert body["summary"]["position_count"] == 1
    assert body["summary"]["transaction_count"] == 7
    pos = body["positions"][0]
    assert pos["security_id"] == sec_id
    assert pos["latest_close"] is not None
    assert pos["market_value"] is not None
    assert pos["unrealized_pnl"] is not None
    assert pos["cash_flow"] == round(body["summary"]["cash_flow"], 2) + 20  # account-level FEE

    # Audit reversal: original stays, REVERSAL row references it, positions recompute.
    rev = client.post(f"/api/v1/ledger/transactions/{sell['id']}/reverse")
    assert rev.status_code == 201, rev.text
    assert rev.json()["tx_type"] == "REVERSAL"
    assert rev.json()["reverses_tx_id"] == sell["id"]
    assert client.post(f"/api/v1/ledger/transactions/{sell['id']}/reverse").status_code == 409
    assert client.post(f"/api/v1/ledger/transactions/{rev.json()['id']}/reverse").status_code == 409

    txs = client.get(
        "/api/v1/ledger/transactions", params={"account_id": acc_id, "limit": 50}
    ).json()
    assert txs["total"] == 8
    original = next(t for t in txs["items"] if t["id"] == sell["id"])
    assert original["is_reversed"] is True
    after_res = client.get("/api/v1/portfolio/positions", params={"account_id": acc_id})
    assert after_res.status_code == 200, after_res.text
    after = after_res.json()
    assert after["summary"]["transaction_count"] == 8
    assert after["summary"]["active_transaction_count"] == 6
    assert after["summary"]["realized_pnl"] != body["summary"]["realized_pnl"]


def test_oversell_rejected_on_derived_positions():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    acc_id = _create_account(client)
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]
    r = client.post(
        "/api/v1/ledger/transactions",
        json={
            "account_id": acc_id,
            "security_id": sec_id,
            "tx_type": "SELL",
            "quantity": 10,
            "price": 10,
        },
    )
    assert r.status_code == 201
    pos = client.get("/api/v1/portfolio/positions", params={"account_id": acc_id})
    assert pos.status_code == 422
    assert pos.json()["detail"]["error"]["code"] == "ledger_invalid"
