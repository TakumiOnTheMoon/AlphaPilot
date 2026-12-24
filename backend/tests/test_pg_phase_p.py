"""Phase P PostgreSQL integration: risk-report, strategy presets (0012), reconciliation-report.

Runs only in CI (needs PostgreSQL); every test is skipped without DATABASE_URL=postgresql.
"""

from __future__ import annotations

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


def _seed_and_buy(client) -> tuple[int, int]:
    """Create an account, buy 100 shares of 600000 at 10 (fee 5) -> returns (account_id, security_id)."""
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    acc = client.post("/api/v1/accounts", json={"name": f"phase-p-{uuid4().hex[:8]}"})
    assert acc.status_code == 201, acc.text
    acc_id = acc.json()["id"]
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]
    r = client.post(
        "/api/v1/ledger/transactions",
        json={
            "account_id": acc_id,
            "security_id": sec_id,
            "tx_type": "BUY",
            "quantity": 100,
            "price": 10,
            "fee": 5,
            "business_time": "2026-01-10T09:30:00Z",
        },
    )
    assert r.status_code == 201, r.text
    return acc_id, sec_id


def test_portfolio_risk_report_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    acc_id, sec_id = _seed_and_buy(client)
    res = client.get("/api/v1/portfolio/risk-report", params={"account_id": acc_id})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["position_count"] == 1
    assert body["cr1_pct"] == pytest.approx(100.0)
    assert body["cr3_pct"] == pytest.approx(100.0)
    assert body["hhi"] == pytest.approx(1.0, abs=1e-4)
    assert body["top_positions"][0]["security_id"] == sec_id
    assert body["top_positions"][0]["weight_pct"] == pytest.approx(100.0)
    # 100% single position -> concentration hint fires.
    hint_codes = {h["code"] for h in body["hints"]}
    assert "single_position_concentration" in hint_codes
    assert "top3_concentration" in hint_codes
    # Remaining cash = -1005 (all-in buy) -> cash share < 0 -> cash_low fires.
    assert "cash_low" in hint_codes
    # Monthly matrix is present and anchored to invested cost.
    assert isinstance(body["monthly_returns"], list)
    assert "drawdown" in body and "current_drawdown_pct" in body["drawdown"]

    missing = client.get("/api/v1/portfolio/risk-report", params={"account_id": 999999})
    assert missing.status_code == 404


def test_migration_0012_roundtrip():
    """0012_strategy_presets must add/drop strategy_presets cleanly (0011 <-> 0012)."""
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0011_auth_mfa_passkeys")
    insp = inspect(get_engine())
    assert "strategy_presets" not in insp.get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "strategy_presets" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("strategy_presets")}
    assert {
        "id",
        "name",
        "mode",
        "strategy_type",
        "params_json",
        "symbols_json",
        "created_at",
    } <= cols
    uqs = {uq["name"] for uq in insp.get_unique_constraints("strategy_presets")}
    assert "uq_strategy_presets_name_mode" in uqs


def test_strategy_presets_api_flow():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    _acc_id, sec_id = _seed_and_buy(client)
    name = f"preset-{uuid4().hex[:8]}"
    created = client.post(
        "/api/v1/backtest/presets",
        json={
            "name": name,
            "mode": "single",
            "strategy_type": "MA_CROSS",
            "params_json": {"fast_window": 5, "slow_window": 20},
            "symbols_json": [sec_id],
        },
    )
    assert created.status_code == 201, created.text
    preset = created.json()
    assert preset["name"] == name
    assert preset["mode"] == "single"
    assert preset["params_json"] == {"fast_window": 5, "slow_window": 20}
    assert preset["symbols_json"] == [sec_id]

    # duplicate (name + mode) rejected
    dup = client.post(
        "/api/v1/backtest/presets",
        json={"name": name, "mode": "single", "strategy_type": "MA_CROSS"},
    )
    assert dup.status_code == 409

    # list contains it
    listed = client.get("/api/v1/backtest/presets", params={"mode": "single"}).json()
    assert any(p["id"] == preset["id"] for p in listed)

    # unknown security -> 404
    bad = client.post(
        "/api/v1/backtest/presets",
        json={
            "name": f"bad-{uuid4().hex[:6]}",
            "mode": "single",
            "strategy_type": "MA_CROSS",
            "symbols_json": [999999],
        },
    )
    assert bad.status_code == 404

    # invalid params -> 422
    invalid = client.post(
        "/api/v1/backtest/presets",
        json={
            "name": f"invalid-{uuid4().hex[:6]}",
            "mode": "single",
            "strategy_type": "MA_CROSS",
            "params_json": {"fast_window": 30, "slow_window": 5},
        },
    )
    assert invalid.status_code == 422

    deleted = client.delete(f"/api/v1/backtest/presets/{preset['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.delete(f"/api/v1/backtest/presets/{preset['id']}").status_code == 404


def test_reconciliation_report_api_and_ai_notes_symbol_filter():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    acc_id, sec_id = _seed_and_buy(client)
    # add a sell + dividend so realized/dividends are non-trivial
    assert (
        client.post(
            "/api/v1/ledger/transactions",
            json={
                "account_id": acc_id,
                "security_id": sec_id,
                "tx_type": "SELL",
                "quantity": 50,
                "price": 12,
                "fee": 3,
                "business_time": "2026-01-20T09:30:00Z",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/ledger/transactions",
            json={
                "account_id": acc_id,
                "security_id": sec_id,
                "tx_type": "DIVIDEND",
                "quantity": 50,
                "price": 0.5,
                "business_time": "2026-01-25T09:30:00Z",
            },
        ).status_code
        == 201
    )

    res = client.get("/api/v1/portfolio/reconciliation-report", params={"account_id": acc_id})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["is_balanced"] is True
    assert abs(body["difference"]) <= body["tolerance"]
    assert body["left_side"] == pytest.approx(body["right_side"], abs=0.01)
    assert body["left_side"] == pytest.approx(
        body["realized_pnl"] + body["dividends"] + (body["unrealized_pnl"] or 0.0), abs=0.02
    )
    assert body["right_side"] == pytest.approx(body["cash"] + body["total_market_value"], abs=0.02)
    assert len(body["positions"]) == 1
    assert body["positions"][0]["security_id"] == sec_id
    assert body["transaction_count"] == 3

    # as_of in the past (before the sell) still balances
    past = client.get(
        "/api/v1/portfolio/reconciliation-report",
        params={"account_id": acc_id, "as_of": "2026-01-12"},
    )
    assert past.status_code == 200, past.text
    assert past.json()["transaction_count"] == 1
    assert past.json()["is_balanced"] is True

    # ai notes symbol filter accepts the code and returns a list
    notes = client.get("/api/v1/ai/notes", params={"symbol": "600000"})
    assert notes.status_code == 200, notes.text
    assert isinstance(notes.json(), list)
