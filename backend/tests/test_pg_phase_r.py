"""Phase R PostgreSQL integration: factor score + screener presets (0015), rebalance/analytics, correlation.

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


def test_migration_0015_roundtrip():
    """0015_screener_presets must create/drop screener_presets cleanly (0014 <-> 0015)."""
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0014_daily_digests")
    assert "screener_presets" not in inspect(get_engine()).get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "screener_presets" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("screener_presets")}
    assert {
        "id",
        "name",
        "filters_json",
        "weights_json",
        "created_at",
        "updated_at",
    } <= cols
    uqs = {uq["name"] for uq in insp.get_unique_constraints("screener_presets")}
    assert "uq_screener_presets_name" in uqs


def test_backtest_analytics_and_portfolio_rebalance_api():
    from fastapi.testclient import TestClient

    from app.db.models import LedgerTransaction
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    with session_scope() as session:
        tx_before = session.query(LedgerTransaction).count()
    securities = client.get("/api/v1/securities", params={"limit": 50}).json()["items"]
    stocks = [s for s in securities if s["security_type"] == "stock"][:2]
    assert len(stocks) == 2
    sec_a, sec_b = stocks[0]["security_id"], stocks[1]["security_id"]

    single = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_a,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 2, "slow_window": 4},
            "initial_cash": 100000,
        },
    )
    assert single.status_code == 201, single.text
    single_body = single.json()
    analytics = single_body["analytics"]
    assert set(analytics) >= {"return_distribution", "rolling", "top_drawdowns"}
    dist = analytics["return_distribution"]
    assert dist["sample_size"] >= 1
    assert sum(bucket["count"] for bucket in dist["histogram"]) == dist["sample_size"]
    assert isinstance(analytics["rolling"], list)
    assert isinstance(analytics["top_drawdowns"], list)
    assert len(analytics["top_drawdowns"]) <= 3

    portfolio = client.post(
        "/api/v1/backtest/portfolio-run",
        json={
            "security_ids": [sec_a, sec_b],
            "strategy": "MA_CROSS",
            "params": {"fast_window": 2, "slow_window": 4},
            "initial_cash": 100000,
            "rebalance_freq": "monthly",
        },
    )
    assert portfolio.status_code == 200, portfolio.text
    pbody = portfolio.json()
    assert pbody["rebalance_freq"] == "monthly"
    assert pbody["analytics"]["return_distribution"]["sample_size"] >= 1
    assert pbody["equity_curve"]
    assert len(pbody["symbols"]) == 2
    assert sum(s["final_equity"] for s in pbody["symbols"]) == pytest.approx(
        pbody["equity_curve"][-1]["equity"], abs=0.05
    )

    bad = client.post(
        "/api/v1/backtest/portfolio-run",
        json={
            "security_ids": [sec_a, sec_b],
            "strategy": "MA_CROSS",
            "params": {"fast_window": 2, "slow_window": 4},
            "rebalance_freq": "weekly",
        },
    )
    assert bad.status_code == 422

    with session_scope() as session:
        assert session.query(LedgerTransaction).count() == tx_before


def test_correlation_portfolio_and_market_api():
    from fastapi.testclient import TestClient

    from app.db.models import LedgerTransaction
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    with session_scope() as session:
        tx_before = session.query(LedgerTransaction).count()
    securities = client.get("/api/v1/securities", params={"limit": 50}).json()["items"]
    stocks = [s for s in securities if s["security_type"] == "stock"]
    assert len(stocks) >= 2
    sec_a, sec_b = stocks[0]["security_id"], stocks[1]["security_id"]

    acc = client.post("/api/v1/accounts", json={"name": f"corr-{uuid4().hex[:8]}"})
    assert acc.status_code == 201, acc.text
    acc_id = acc.json()["id"]
    for sid in (sec_a, sec_b):
        tx = client.post(
            "/api/v1/ledger/transactions",
            json={
                "account_id": acc_id,
                "security_id": sid,
                "tx_type": "BUY",
                "quantity": 100,
                "price": 10,
                "fee": 5,
                "business_time": "2026-01-10T09:30:00Z",
            },
        )
        assert tx.status_code == 201, tx.text

    port = client.get("/api/v1/portfolio/correlation", params={"account_id": acc_id, "window": 60})
    assert port.status_code == 200, port.text
    body = port.json()
    assert body["window"] == 60
    assert [s["security_id"] for s in body["symbols"]] == sorted([sec_a, sec_b])
    assert len(body["matrix"]) == 2
    assert body["matrix"][0][0] == 1.0 and body["matrix"][1][1] == 1.0
    assert body["matrix"][0][1] == body["matrix"][1][0]
    assert body["common_dates"] >= 60
    assert body["returns_used"] >= 60
    assert body["insufficient_data"] is False
    assert body["note"]

    # Account with one holding -> graceful insufficient_data response.
    one_acc = client.post("/api/v1/accounts", json={"name": f"corr1-{uuid4().hex[:8]}"})
    one_id = one_acc.json()["id"]
    tx = client.post(
        "/api/v1/ledger/transactions",
        json={
            "account_id": one_id,
            "security_id": sec_a,
            "tx_type": "BUY",
            "quantity": 100,
            "price": 10,
            "fee": 5,
            "business_time": "2026-01-10T09:30:00Z",
        },
    )
    assert tx.status_code == 201
    one = client.get("/api/v1/portfolio/correlation", params={"account_id": one_id})
    assert one.status_code == 200
    assert one.json()["insufficient_data"] is True
    assert one.json()["matrix"] == []
    assert (
        client.get("/api/v1/portfolio/correlation", params={"account_id": 999999}).status_code
        == 404
    )

    market = client.post(
        "/api/v1/market/correlation",
        json={"symbols": [sec_a, sec_b], "window": 120},
    )
    assert market.status_code == 200, market.text
    mbody = market.json()
    assert mbody["window"] == 120
    assert len(mbody["symbols"]) == 2
    assert len(mbody["matrix"]) == 2
    assert mbody["matrix"][0][0] == 1.0
    assert mbody["insufficient_data"] is False

    bad_count = client.post("/api/v1/market/correlation", json={"symbols": [sec_a]})
    assert bad_count.status_code == 422
    missing = client.post("/api/v1/market/correlation", json={"symbols": [sec_a, 999999]})
    assert missing.status_code == 404

    with session_scope() as session:
        assert session.query(LedgerTransaction).count() == tx_before + 3


def test_screener_factor_score_and_presets_api():
    from fastapi.testclient import TestClient

    from app.db.models import LedgerTransaction
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    with session_scope() as session:
        tx_before = session.query(LedgerTransaction).count()

    scored = client.post(
        "/api/v1/market/screener/score",
        json={
            "board": "ALL",
            "include_st": True,
            "weights": {
                "momentum": 40,
                "trend": 30,
                "volume": 20,
                "low_volatility": 10,
            },
            "limit": 10,
        },
    )
    assert scored.status_code == 200, scored.text
    body = scored.json()
    assert body["total"] >= 2
    assert len(body["items"]) <= 10
    assert body["weights"] == {
        "momentum": 0.4,
        "trend": 0.3,
        "volume": 0.2,
        "low_volatility": 0.1,
    }
    assert body["note"]
    totals = [item["total_score"] for item in body["items"]]
    assert totals == sorted(totals, reverse=True)
    assert [item["rank"] for item in body["items"][:3]] == [1, 2, 3]
    first = body["items"][0]
    assert set(first["factor_scores"]) == {"momentum", "trend", "volume", "low_volatility"}
    assert set(first["factor_raw"]) == {
        "momentum_20_pct",
        "momentum_60_pct",
        "trend_ma20_pct",
        "trend_ma60_pct",
        "volume_ratio_5_20",
        "volatility_20_ann_pct",
    }
    assert first["score"] == pytest.approx(first["total_score"])

    # Invalid weights are rejected (negative / all-zero).
    neg = client.post("/api/v1/market/screener/score", json={"weights": {"momentum": -1}})
    assert neg.status_code == 422
    assert neg.json()["detail"]["error"]["code"] == "validation_error"
    zero = client.post(
        "/api/v1/market/screener/score",
        json={
            "weights": {
                "momentum": 0,
                "trend": 0,
                "volume": 0,
                "low_volatility": 0,
            }
        },
    )
    assert zero.status_code == 422

    # ---- presets CRUD ----
    name = f"screener-preset-{uuid4().hex[:8]}"
    created = client.post(
        "/api/v1/market/screener/presets",
        json={
            "name": name,
            "filters_json": {"board": "MAIN", "momentum_days": 20, "include_st": False},
            "weights_json": {
                "momentum": 50,
                "trend": 25,
                "volume": 25,
                "low_volatility": 0,
            },
        },
    )
    assert created.status_code == 201, created.text
    preset = created.json()
    assert preset["name"] == name
    assert preset["filters_json"]["board"] == "MAIN"
    assert preset["filters_json"]["momentum_days"] == 20
    assert preset["weights_json"] == {
        "momentum": 0.5,
        "trend": 0.25,
        "volume": 0.25,
        "low_volatility": 0.0,
    }

    duplicate = client.post("/api/v1/market/screener/presets", json={"name": name})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["error"]["code"] == "duplicate_preset"

    bad_filter = client.post(
        "/api/v1/market/screener/presets",
        json={"name": f"bad-{uuid4().hex[:6]}", "filters_json": {"bogus": 1}},
    )
    assert bad_filter.status_code == 422

    listed = client.get("/api/v1/market/screener/presets")
    assert listed.status_code == 200, listed.text
    assert any(item["id"] == preset["id"] for item in listed.json())

    deleted = client.delete(f"/api/v1/market/screener/presets/{preset['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True, "id": preset["id"]}
    missing = client.delete(f"/api/v1/market/screener/presets/{preset['id']}")
    assert missing.status_code == 404

    # Read-only scoring/presets must never touch ledger facts.
    with session_scope() as session:
        assert session.query(LedgerTransaction).count() == tx_before
