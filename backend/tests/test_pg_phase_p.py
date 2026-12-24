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
