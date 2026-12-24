"""Phase S PostgreSQL integration: walk-forward + Monte Carlo (and later watchlist tags/search).

Runs only in CI/local PG (requires DATABASE_URL=postgresql). Every test is skipped without PG.
"""

from __future__ import annotations

import os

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


def test_migration_0016_roundtrip():
    """0016_watchlist_tags must add/drop watchlist_items.tags_json with a GIN index."""
    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0015_screener_presets")
    cols = {c["name"] for c in inspect(get_engine()).get_columns("watchlist_items")}
    assert "tags_json" not in cols
    assert "note" in cols

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    cols = {c["name"] for c in insp.get_columns("watchlist_items")}
    assert "tags_json" in cols
    indexes = {idx["name"] for idx in insp.get_indexes("watchlist_items")}
    assert "ix_watchlist_items_tags_json" in indexes


def test_watchlist_tags_notes_and_market_search_api():
    from urllib.parse import quote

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
    stock = next(s for s in securities if s["security_type"] == "stock")

    created = client.post(
        "/api/v1/watchlists/items",
        json={
            "security_id": stock["security_id"],
            "note": "关注突破",
            "tags": ["#龙头", " 龙头 ", "低估值"],
        },
    )
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["note"] == "关注突破"
    assert item["tags"] == ["龙头", "低估值"]
    assert item["tags_json"] == ["龙头", "低估值"]
    item_id = item["id"]

    appended = client.post(
        f"/api/v1/watchlists/items/{item_id}/tags", json={"tags": ["观察", "龙头"]}
    )
    assert appended.status_code == 200, appended.text
    assert appended.json()["tags"] == ["龙头", "低估值", "观察"]

    patched = client.patch(
        f"/api/v1/watchlists/items/{item_id}",
        json={"note": " 等待回踩 ", "tags": ["核心", "低估值"]},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["note"] == "等待回踩"
    assert patched.json()["tags"] == ["核心", "低估值"]

    removed = client.delete(f"/api/v1/watchlists/items/{item_id}/tags/{quote('低估值')}")
    assert removed.status_code == 200, removed.text
    assert removed.json()["tags"] == ["核心"]

    bad = client.patch(
        f"/api/v1/watchlists/items/{item_id}", json={"tags": [f"t{i}" for i in range(9)]}
    )
    assert bad.status_code == 422
    missing = client.patch("/api/v1/watchlists/items/999999999", json={"note": "x"})
    assert missing.status_code == 404

    listed = client.get("/api/v1/watchlists")
    assert listed.status_code == 200
    found = next(it for wl in listed.json() for it in wl["items"] if it["id"] == item_id)
    assert found["tags"] == ["核心"]
    assert found["note"] == "等待回踩"

    by_code = client.get("/api/v1/market/search", params={"q": stock["code"][:4]})
    assert by_code.status_code == 200, by_code.text
    assert 1 <= len(by_code.json()["items"]) <= 10
    assert any(it["security_id"] == stock["security_id"] for it in by_code.json()["items"])
    by_name = client.get("/api/v1/market/search", params={"q": stock["name"][:1]})
    assert by_name.status_code == 200
    empty = client.get("/api/v1/market/search", params={"q": "   "})
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    none = client.get("/api/v1/market/search", params={"q": "不存在标的XYZ"})
    assert none.status_code == 200
    assert none.json()["items"] == []
    assert created.json()["added_at"]

    # cleanup so other tests start from a clean watchlist item state
    client.delete(f"/api/v1/watchlists/items/{item_id}")
    with session_scope() as session:
        assert session.query(LedgerTransaction).count() == tx_before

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
    assert stocks
    sec_id = stocks[0]["security_id"]

    wf = client.post(
        "/api/v1/backtest/walk-forward",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "param_grid": {"fast_window": [2, 3], "slow_window": [5, 8]},
            "train_days": 30,
            "test_days": 10,
            "step_days": 10,
        },
    )
    assert wf.status_code == 200, wf.text
    body = wf.json()
    assert body["window_count"] >= 1
    assert len(body["windows"]) == body["window_count"]
    for window in body["windows"]:
        assert window["train_end"] < window["test_start"]
    assert body["oos_equity_curve"]
    assert body["notice"]

    bad_wf = client.post(
        "/api/v1/backtest/walk-forward",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "train_days": 500,
            "test_days": 500,
            "step_days": 10,
        },
    )
    assert bad_wf.status_code == 422

    run = client.post(
        "/api/v1/backtest/runs",
        json={
            "security_id": sec_id,
            "strategy": "MA_CROSS",
            "params": {"fast_window": 2, "slow_window": 4},
            "initial_cash": 100000,
        },
    )
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]

    mc = client.post(
        "/api/v1/backtest/monte-carlo",
        json={"run_id": run_id, "n_paths": 50, "seed": 42},
    )
    assert mc.status_code == 200, mc.text
    mc_body = mc.json()
    assert mc_body["source"] == "run"
    assert mc_body["run_id"] == run_id
    assert mc_body["n_paths"] == 50
    assert len(mc_body["fan_curve"]) == mc_body["horizon"] + 1
    assert set(mc_body["terminal_percentiles"]) == {"p5", "p25", "p50", "p75", "p95"}
    assert 0.0 <= mc_body["tail_survival_probability"] <= 1.0

    mc_returns = client.post(
        "/api/v1/backtest/monte-carlo",
        json={"returns": [1.0, -0.5, 0.8, -1.2], "n_paths": 20, "seed": 42, "horizon": 10},
    )
    assert mc_returns.status_code == 200, mc_returns.text
    assert mc_returns.json()["source"] == "returns"
    assert mc_returns.json()["horizon"] == 10

    missing = client.post("/api/v1/backtest/monte-carlo", json={"run_id": 999999999})
    assert missing.status_code == 404
    bad_source = client.post("/api/v1/backtest/monte-carlo", json={})
    assert bad_source.status_code == 422

    with session_scope() as session:
        assert session.query(LedgerTransaction).count() == tx_before


def test_backtest_compare_api_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    securities = client.get("/api/v1/securities", params={"limit": 50}).json()["items"]
    stocks = [s for s in securities if s["security_type"] == "stock"]
    assert len(stocks) >= 2
    run_ids: list[int] = []
    for stock, fast, slow in ((stocks[0], 2, 4), (stocks[1], 3, 6)):
        res = client.post(
            "/api/v1/backtest/runs",
            json={
                "security_id": stock["security_id"],
                "strategy": "MA_CROSS",
                "params": {"fast_window": fast, "slow_window": slow},
                "initial_cash": 100000,
            },
        )
        assert res.status_code == 201, res.text
        run_ids.append(res.json()["id"])

    compared = client.get(
        "/api/v1/backtest/runs/compare", params={"ids": ",".join(map(str, run_ids))}
    )
    assert compared.status_code == 200, compared.text
    body = compared.json()
    assert body["run_ids"] == run_ids
    assert len(body["items"]) == 2
    assert len(body["curves"]) == 2
    assert body["aligned_dates"]
    assert body["metric_matrix"]
    assert "sharpe_ratio" in body["best_by_metric"]
    item = body["items"][0]
    assert item["normalized_curve"]
    assert item["normalized_curve"][0]["value"] == pytest.approx(1.0)
    assert {"fee_drag_ratio_pct", "turnover_ratio", "annualized_volatility_pct"} <= set(
        item["metrics"]
    )

    assert (
        client.get("/api/v1/backtest/runs/compare", params={"ids": str(run_ids[0])}).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/backtest/runs/compare", params={"ids": f"{run_ids[0]},{run_ids[0]}"}
        ).status_code
        == 422
    )
    assert client.get("/api/v1/backtest/runs/compare", params={"ids": "1,abc"}).status_code == 422
    assert (
        client.get(
            "/api/v1/backtest/runs/compare", params={"ids": f"{run_ids[0]},999999999"}
        ).status_code
        == 404
    )
