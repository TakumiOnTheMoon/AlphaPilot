"""Phase G PostgreSQL integration tests (migration 0006, backtest API, ledger isolation)."""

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


def test_migration_0006_roundtrip():
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0005_alerts_and_notifications")
    assert "backtest_runs" not in inspect(get_engine()).get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "backtest_runs" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("backtest_runs")}
    assert {
        "id",
        "strategy_name",
        "params",
        "security_id",
        "start_date",
        "end_date",
        "initial_cash",
        "fee_rate",
        "slippage_bps",
        "metrics",
        "equity_curve",
        "trades",
        "data_source",
        "captured_at",
    } <= cols


def test_backtest_api_full_chain_and_no_ledger_pollution():
    from fastapi.testclient import TestClient

    from app.db.models import LedgerTransaction
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0]["security_id"]
    with session_scope() as session:
        ledger_before = session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0

    strategies = client.get("/api/v1/backtest/strategies")
    assert strategies.status_code == 200
    assert {s["name"] for s in strategies.json()} == {
        "MA_CROSS",
        "MOMENTUM",
        "bollinger_reversion",
        "turtle_breakout",
        "rsi_reversion",
    }
    assert all(s["parameters"] for s in strategies.json())

    # Reject unknown params / code strings (no eval/exec).
    bad = client.post(
        "/api/v1/backtest/runs",
        json={"security_id": sid, "strategy": "MA_CROSS", "params": {"code": "os.system('x')"}},
    )
    assert bad.status_code == 422

    created = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sid,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
            "initial_cash": 100000,
            "fee_rate": 0.0003,
            "slippage_bps": 5,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["data_source"] == "mock"
    assert "历史模拟" in body["notice"]
    assert body["metrics"]["trade_count"] == len(body["trades"])
    assert body["metrics"]["bar_count"] == len(body["equity_curve"])
    assert body["metrics"]["max_drawdown_pct"] >= 0
    assert body["metrics"]["skipped_quality_bars"] >= 0
    assert body["trades"] and all(t["fill_date"] > t["signal_date"] for t in body["trades"])

    momentum = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sid,
            "strategy": "MOMENTUM",
            "params": {"lookback_window": 10, "threshold_pct": 2.0},
        },
    )
    assert momentum.status_code == 201, momentum.text
    assert momentum.json()["strategy_name"] == "MOMENTUM"

    listed = client.get("/api/v1/backtest/runs", params={"security_id": sid})
    assert listed.status_code == 200
    assert len(listed.json()) >= 2
    detail = client.get(f"/api/v1/backtest/runs/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["equity_curve"] == body["equity_curve"]
    assert client.get("/api/v1/backtest/runs/999999").status_code == 404

    # No ledger pollution and no backtest write/trading tools in MCP.
    with session_scope() as session:
        assert (
            session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0
        ) == ledger_before
    tools = client.get("/api/v1/mcp/tools").json()
    names = {t["name"] for t in tools["tools"]}
    assert "get_backtest_runs" in names
    assert all(t["read_only"] and t["side_effects"] == "none" for t in tools["tools"])
    assert not any("backtest" in n and "run" in n and "get_" not in n for n in names)
    assert not any("order" in n or "trade" in n for n in names)
    rpc = client.post(
        "/api/v1/mcp/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_backtest_runs", "arguments": {"limit": 10}},
        },
    )
    assert "error" not in rpc.json()
    assert isinstance(rpc.json()["result"]["content"][0]["json"], list)
