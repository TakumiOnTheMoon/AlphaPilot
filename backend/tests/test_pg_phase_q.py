"""Phase Q PostgreSQL integration: multi-account ledger (0013), chart-data, daily digest (0014).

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


def _seed_and_buy(
    client, price: float = 10.0, quantity: int = 100, suffix: str = ""
) -> tuple[int, int]:
    """Create an account (via Phase Q registry API), buy shares -> returns (account_id, security_id)."""
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    acc = client.post(
        "/api/v1/portfolio/accounts",
        json={"name": f"phase-q-{uuid4().hex[:8]}{suffix}", "broker_label": "测试券商"},
    )
    assert acc.status_code == 201, acc.text
    acc_id = acc.json()["id"]
    ledger_account_id = acc.json()["ledger_account_id"]
    sec_id = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]
    r = client.post(
        "/api/v1/ledger/transactions",
        json={
            "account_id": ledger_account_id,
            "security_id": sec_id,
            "tx_type": "BUY",
            "quantity": quantity,
            "price": price,
            "fee": 5,
            "business_time": "2026-01-10T09:30:00Z",
        },
    )
    assert r.status_code == 201, r.text
    return acc_id, sec_id


def test_migration_0013_roundtrip():
    """0013_portfolio_accounts must create/drop portfolio_accounts cleanly (0012 <-> 0013)."""
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0012_strategy_presets")
    insp = inspect(get_engine())
    assert "portfolio_accounts" not in insp.get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "portfolio_accounts" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("portfolio_accounts")}
    assert {
        "id",
        "name",
        "broker_label",
        "currency",
        "is_default",
        "note",
        "created_at",
    } <= cols
    uqs = {uq["name"] for uq in insp.get_unique_constraints("portfolio_accounts")}
    assert "uq_portfolio_accounts_name" in uqs


def test_portfolio_accounts_api_and_all_summary():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    a_id, sec_id = _seed_and_buy(client)
    b_id, _ = _seed_and_buy(client, price=20.0, quantity=50)

    listed = client.get("/api/v1/portfolio/accounts")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["count"] >= 2
    by_id = {a["id"]: a for a in body["accounts"]}
    assert a_id in by_id and b_id in by_id
    assert by_id[a_id]["position_count"] == 1
    assert by_id[a_id]["total_market_value"] > 0
    assert by_id[a_id]["net_value"] == pytest.approx(
        by_id[a_id]["total_market_value"] + by_id[a_id]["cash"], abs=0.01
    )

    # duplicate name rejected
    dup = client.post("/api/v1/portfolio/accounts", json={"name": by_id[a_id]["name"]})
    assert dup.status_code == 409
    assert dup.json()["detail"]["error"]["code"] == "duplicate_account"

    # single-account summary
    single = client.get("/api/v1/portfolio/summary", params={"account_id": a_id})
    assert single.status_code == 200, single.text
    s = single.json()
    assert s["scope"] == "single"
    assert s["account_id"] == a_id
    assert s["position_count"] == 1
    assert s["net_value"] == pytest.approx(by_id[a_id]["net_value"], abs=0.01)

    # ALL aggregate covers every account
    agg = client.get("/api/v1/portfolio/summary", params={"account_id": "ALL"})
    assert agg.status_code == 200, agg.text
    g = agg.json()
    assert g["scope"] == "ALL"
    assert g["account_count"] == body["count"]
    assert g["position_count"] >= 2
    assert g["net_value"] == pytest.approx(body["total_net_value"], abs=0.05)
    assert len(g["accounts"]) == body["count"]

    # unknown account -> 404; invalid account_id -> 422
    assert client.get("/api/v1/portfolio/summary", params={"account_id": 999999}).status_code == 404
    assert (
        client.get("/api/v1/portfolio/summary", params={"account_id": "bogus"}).status_code == 422
    )

    # ledger facts untouched: the buy is still on the original ledger account id
    txs = client.get(
        "/api/v1/ledger/transactions", params={"account_id": by_id[a_id]["ledger_account_id"]}
    )
    assert txs.status_code == 200
    assert txs.json()["total"] >= 1


def test_chart_data_api_with_ma_and_markers():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    acc_id, sec_id = _seed_and_buy(client)
    accounts = client.get("/api/v1/portfolio/accounts").json()["accounts"]
    ledger_id = next(a["ledger_account_id"] for a in accounts if a["id"] == acc_id)

    r = client.get(
        f"/api/v1/securities/{sec_id}/chart-data",
        params={"range": "6m", "account_id": ledger_id},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["security_id"] == sec_id
    assert body["range"] == "6m"
    assert body["ma_windows"] == [5, 10, 20, 60]
    assert body["bars"]
    last = body["bars"][-1]
    assert {"open", "high", "low", "close", "volume", "ma5", "ma10", "ma20", "ma60"} <= set(last)
    assert last["ma5"] is not None and last["ma20"] is not None and last["ma60"] is not None
    assert body["markers_visible"] is True
    buy_markers = [m for m in body["markers"] if m["side"] == "B"]
    assert buy_markers
    assert buy_markers[0]["quantity"] == 100
    assert buy_markers[0]["account_id"] == ledger_id
    bar_dates = {b["trade_date"] for b in body["bars"]}
    assert buy_markers[0]["trade_date"] in bar_dates

    one_month = client.get(f"/api/v1/securities/{sec_id}/chart-data", params={"range": "1m"})
    assert one_month.status_code == 200
    assert len(one_month.json()["bars"]) <= len(body["bars"])

    # Range validation / not found.
    bad_range = client.get(f"/api/v1/securities/{sec_id}/chart-data", params={"range": "5y"})
    assert bad_range.status_code == 422
    assert bad_range.json()["detail"]["error"]["code"] == "validation_error"
    assert client.get("/api/v1/securities/999999/chart-data").status_code == 404
    assert (
        client.get(
            f"/api/v1/securities/{sec_id}/chart-data", params={"account_id": 999999}
        ).status_code
        == 404
    )


def test_migration_0014_roundtrip():
    """0014_daily_digests must create/drop daily_digests cleanly (0013 <-> 0014)."""
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0013_portfolio_accounts")
    assert "daily_digests" not in inspect(get_engine()).get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "daily_digests" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("daily_digests")}
    assert {
        "id",
        "trade_date",
        "title",
        "summary",
        "sections",
        "warnings",
        "market_snapshot",
        "portfolio_snapshot",
        "alert_snapshot",
        "evidence_refs",
        "data_source",
        "generated_at",
    } <= cols
    uqs = {uq["name"] for uq in insp.get_unique_constraints("daily_digests")}
    assert "uq_daily_digests_trade_date" in uqs


def test_digest_generate_detail_list_flow():
    from fastapi.testclient import TestClient

    from app.db.models import DailyDigest, LedgerTransaction
    from app.db.session import session_scope
    from app.main import app

    client = TestClient(app)
    _seed_and_buy(client)
    with session_scope() as session:
        ledger_before = session.query(LedgerTransaction).count()

    generated = client.post("/api/v1/digest/generate", json={"trade_date": "2026-06-30"})
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body["trade_date"] == "2026-06-30"
    assert body["title"].startswith("2026-06-30")
    assert body["summary"]
    section_keys = [s["key"] for s in body["sections"]]
    assert section_keys == ["market", "watchlist", "portfolio", "alerts"]
    assert body["market_snapshot"]["indices"]
    assert body["market_snapshot"]["breadth"]["total"] > 0
    assert body["portfolio_snapshot"]["has_data"] is True
    assert body["portfolio_snapshot"]["position_count"] >= 1
    assert body["evidence_refs"]
    assert any("不构成投资建议" in w for w in body["warnings"])

    detail = client.get("/api/v1/digest/2026-06-30")
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == body["id"]

    listed = client.get("/api/v1/digest/list", params={"limit": 10, "offset": 0})
    assert listed.status_code == 200, listed.text
    listed_body = listed.json()
    assert listed_body["total"] >= 1
    assert any(item["id"] == body["id"] for item in listed_body["items"])

    # Regenerating the same date updates in place (unique trade_date, no duplicate row).
    with session_scope() as session:
        count_before = session.query(DailyDigest).count()
    again = client.post("/api/v1/digest/generate", json={"trade_date": "2026-06-30"})
    assert again.status_code == 200, again.text
    assert again.json()["id"] == body["id"]
    with session_scope() as session:
        assert session.query(DailyDigest).count() == count_before
        assert session.query(LedgerTransaction).count() == ledger_before

    # Default trade date = latest stored market trade date.
    default = client.post("/api/v1/digest/generate")
    assert default.status_code == 200, default.text
    assert default.json()["trade_date"]

    assert client.get("/api/v1/digest/1999-01-01").status_code == 404
    no_data = client.post("/api/v1/digest/generate", json={"trade_date": "1990-01-01"})
    assert no_data.status_code == 422
    assert no_data.json()["detail"]["error"]["code"] == "no_market_data"
