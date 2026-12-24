"""Phase J PostgreSQL integration tests (board detection via API, grid search, no ledger writes)."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import func, select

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


def _client_and_sid(code: str):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"q": code}).json()["items"]
    return client, items[0]["security_id"]


def test_board_limit_auto_detection_via_api():
    client, sid_main = _client_and_sid("600000")
    r_main = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sid_main,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
        },
    )
    assert r_main.status_code == 201, r_main.text
    rules = r_main.json()["market_rules"]
    assert rules["board_type"] == "MAIN"
    assert rules["limit_up_pct"] == 10.0 and rules["limit_down_pct"] == 10.0

    _, sid_chinext = _client_and_sid("300750")
    r_gem = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sid_chinext,
            "strategy": "MOMENTUM",
            "params": {"lookback_window": 10, "threshold_pct": 2},
        },
    )
    assert r_gem.status_code == 201, r_gem.text
    gem_rules = r_gem.json()["market_rules"]
    assert gem_rules["board_type"] == "CHINEXT"
    assert gem_rules["limit_up_pct"] == 20.0 and gem_rules["limit_down_pct"] == 20.0

    # Explicit thresholds still override the inferred board limits.
    r_override = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sid_chinext,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 5, "slow_window": 20},
            "market_rules": {"limit_up_pct": 15.0, "limit_down_pct": 15.0},
        },
    )
    assert r_override.status_code == 201
    assert r_override.json()["market_rules"]["limit_up_pct"] == 15.0
    assert r_override.json()["market_rules"]["board_type"] == "CHINEXT"


def test_grid_search_api_ranking_filtering_and_no_ledger_pollution():
    from app.db.models import BacktestRun, LedgerTransaction
    from app.db.session import session_scope

    client, sid = _client_and_sid("600000")
    with session_scope() as session:
        ledger_before = session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0
        runs_before = session.scalar(select(func.count()).select_from(BacktestRun)) or 0

    base = {
        "security_id": sid,
        "strategy": "MA_CROSS",
        "start_date": "2026-01-01",
        "end_date": "2026-06-30",
        "split_date": "2026-04-01",
        "initial_cash": 100000,
    }
    # No split -> 422.
    no_split = {k: v for k, v in base.items() if k != "split_date"}
    assert client.post("/api/v1/backtest/grid-search", json=no_split).status_code == 422

    # 30 combos > 25 -> 422.
    too_many = {
        **base,
        "param_grid": {"fast_window": [2, 3, 4, 5, 6, 7], "slow_window": [10, 11, 12, 13, 14]},
    }
    res_too_many = client.post("/api/v1/backtest/grid-search", json=too_many)
    assert res_too_many.status_code == 422
    assert "超过上限" in res_too_many.json()["detail"]["error"]["message"]

    res = client.post(
        "/api/v1/backtest/grid-search",
        json={**base, "param_grid": {"fast_window": [3, 5, 20], "slow_window": [10, 20]}},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["evaluated"] == 4  # fast=20 >= slow=10/20 filtered out
    assert body["skipped_invalid"] == 2
    assert body["total_combinations"] == 6
    assert body["sort_by"] == "in_sample_total_return"
    assert body["persisted_run_ids"] == []
    assert body["risk_free_rate"] == 0.02
    ranks = [row["rank"] for row in body["rows"]]
    assert ranks == [1, 2, 3, 4]
    is_returns = [row["in_sample_metrics"]["total_return_pct"] for row in body["rows"]]
    assert is_returns == sorted(is_returns, reverse=True)
    for row in body["rows"]:
        assert row["oos_degradation"] == round(
            row["in_sample_metrics"]["total_return_pct"] - row["oos_metrics"]["total_return_pct"], 2
        )
        assert row["in_sample_metrics"]["bar_count"] > 0
        assert row["oos_metrics"]["bar_count"] > 0
        assert "sharpe_ratio" in row["in_sample_metrics"]
        assert "calmar_ratio" in row["in_sample_metrics"]

    # Phase L: risk-adjusted sort keys are whitelisted and still IS-only.
    for sort_by in ("in_sample_sharpe", "in_sample_calmar"):
        res_sorted = client.post(
            "/api/v1/backtest/grid-search",
            json={
                **base,
                "param_grid": {"fast_window": [3, 5], "slow_window": [20]},
                "sort_by": sort_by,
            },
        )
        assert res_sorted.status_code == 200, res_sorted.text
        assert res_sorted.json()["sort_by"] == sort_by
        assert res_sorted.json()["risk_free_rate"] == 0.02
    bad_sort = client.post(
        "/api/v1/backtest/grid-search",
        json={
            **base,
            "param_grid": {"fast_window": [5], "slow_window": [20]},
            "sort_by": "oos_return",
        },
    )
    assert bad_sort.status_code == 422

    with session_scope() as session:
        assert (
            session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0
        ) == ledger_before
        assert (session.scalar(select(func.count()).select_from(BacktestRun)) or 0) == runs_before

    # persist=true stores each evaluated run (optional) without touching the ledger.
    persisted = client.post(
        "/api/v1/backtest/grid-search",
        json={**base, "param_grid": {"fast_window": [5], "slow_window": [20]}, "persist": True},
    )
    assert persisted.status_code == 200, persisted.text
    pbody = persisted.json()
    assert len(pbody["persisted_run_ids"]) == 1
    with session_scope() as session:
        assert (
            session.scalar(select(func.count()).select_from(BacktestRun)) or 0
        ) == runs_before + 1
        assert (
            session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0
        ) == ledger_before
