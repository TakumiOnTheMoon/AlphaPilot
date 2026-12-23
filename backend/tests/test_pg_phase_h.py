"""Phase H PostgreSQL integration tests (migration 0007, realism API, ledger isolation)."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import func, inspect, select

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


def test_migration_0007_roundtrip():
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0006_backtest_runs")
    cols = {c["name"] for c in inspect(get_engine()).get_columns("backtest_runs")}
    assert "market_rules" not in cols and "benchmark_security_id" not in cols

    command.upgrade(cfg, "head")
    cols = {c["name"] for c in inspect(get_engine()).get_columns("backtest_runs")}
    assert {
        "market_rules",
        "fee_model",
        "benchmark_security_id",
        "benchmark_metrics",
        "benchmark_curve",
        "split_config",
        "in_sample_metrics",
        "oos_metrics",
        "blocked_signals",
    } <= cols


def test_realism_full_chain_and_no_ledger_pollution():
    from fastapi.testclient import TestClient

    from app.db.models import LedgerTransaction
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    securities = client.get("/api/v1/securities", params={"limit": 100}).json()["items"]
    sid = next(s["security_id"] for s in securities if s["code"] == "600000")
    bench_id = next(s["security_id"] for s in securities if s["security_type"] == "index")
    with session_scope() as session:
        ledger_before = session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0

    payload = {
        "security_id": sid,
        "strategy": "MA_CROSS",
        "params": {"fast_window": 5, "slow_window": 20},
        "initial_cash": 100000,
        "market_rules": {
            "enable_t_plus_one": True,
            "enable_price_limits": True,
            "limit_up_pct": 10.0,
        },
        "fee_model": {
            "commission_rate": 0.0003,
            "min_commission": 5.0,
            "stamp_tax_rate": 0.0005,
            "transfer_fee_rate": 0.00001,
            "slippage_bps": 5,
        },
        "benchmark_security_id": bench_id,
        "split_date": "2026-03-01",
    }
    created = client.post("/api/v1/backtest/runs", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["market_rules"]["enable_t_plus_one"] is True
    assert body["fee_model"]["min_commission"] == 5.0
    assert body["benchmark_security_id"] == bench_id
    assert body["benchmark_metrics"]["excess_return_pct"] is not None
    assert body["benchmark_curve"]
    assert body["split_config"]["split_date"] == "2026-03-01"
    assert body["in_sample_metrics"]["bar_count"] > 0
    assert body["oos_metrics"]["bar_count"] > 0
    assert body["in_sample_metrics"]["end_date"] < "2026-03-01"
    assert body["oos_metrics"]["start_date"] >= "2026-03-01"
    assert isinstance(body["blocked_signals"], list)
    for t in body["trades"]:
        assert t["fee"] == pytest.approx(
            t["commission"] + t["stamp_tax"] + t["transfer_fee"], abs=0.01
        )
        assert (t["stamp_tax"] == 0) if t["side"] == "BUY" else (t["stamp_tax"] > 0)

    detail = client.get(f"/api/v1/backtest/runs/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["benchmark_curve"] == body["benchmark_curve"]
    assert detail.json()["oos_metrics"] == body["oos_metrics"]

    # Invalid rule fields rejected, benchmark not found -> 404.
    assert (
        client.post(
            "/api/v1/backtest/runs",
            json={**payload, "market_rules": {"eval": "os.system('x')"}},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/backtest/runs",
            json={**payload, "benchmark_security_id": 999999},
        ).status_code
        == 404
    )

    with session_scope() as session:
        assert (
            session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0
        ) == ledger_before
