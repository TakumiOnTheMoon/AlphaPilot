"""F08: single-symbol 5-strategy backtest comparison (same-caliber + graceful degradation)."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, time, timedelta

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


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _bars(count: int, *, trend: float = 0.35):
    from app.domain.backtest import BacktestBar

    base = date(2026, 1, 1)
    return [
        BacktestBar(
            id=i + 1,
            trade_date=base + timedelta(days=i),
            open=round(100.0 + trend * i, 2),
            high=round(101.0 + trend * i, 2),
            low=round(99.0 + trend * i, 2),
            close=round(100.0 + trend * i, 2),
            volume=100000.0,
            disclosed_at=datetime.combine(base + timedelta(days=i), time(9, 0), tzinfo=UTC),
        )
        for i in range(count)
    ]


def test_compare_strategies_pure_modes_and_insufficient():
    from app.domain.strategy_compare import (
        DEFAULT_STRATEGY_ORDER,
        compare_strategies_pure,
    )

    for mode in ("stateless_target_weight", "stateful_event"):
        result = compare_strategies_pure(
            _bars(80),
            execution_model=mode,
            tolerate_insufficient_data=True,
            sort_by_sharpe=True,
        )
        assert result.execution_model == mode
        assert len(result.rows) == 5
        assert {r.strategy for r in result.rows} == set(DEFAULT_STRATEGY_ORDER)
        assert all(r.status == "ok" for r in result.rows)
        assert all(r.execution_model == mode for r in result.rows)
        sharpes = [
            r.metrics["sharpe_ratio"] for r in result.rows if r.metrics["sharpe_ratio"] is not None
        ]
        assert sharpes == sorted(sharpes, reverse=True)
        assert result.best_sharpe_strategy == result.best_sharpe
        assert result.lowest_drawdown_strategy == result.lowest_drawdown
        assert result.best_sharpe_strategy in {r.strategy for r in result.rows}

    short = compare_strategies_pure(
        _bars(12),
        tolerate_insufficient_data=True,
        sort_by_sharpe=True,
    )
    statuses = {r.strategy: r.status for r in short.rows}
    assert statuses["MOMENTUM"] == "ok"
    assert statuses["MA_CROSS"] == "insufficient_data"
    assert statuses["turtle_breakout"] == "insufficient_data"
    assert short.best_sharpe_strategy == "MOMENTUM"


def test_compare_strategies_api_aliases_and_ranking():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]

    resp = client.post(
        "/api/v1/backtest/compare-strategies",
        json={
            "symbol": sid,
            "execution_mode": "stateful_event",
            "initial_capital": 200000,
            "fee_bps": 3.0,
            "slippage_bps": 5.0,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["security_id"] == sid
    assert body["execution_model"] == "stateful_event"
    assert len(body["rows"]) == 5
    assert all(r["status"] == "ok" for r in body["rows"])
    assert body["best_sharpe_strategy"] == body["best_sharpe"]
    assert body["lowest_drawdown_strategy"] == body["lowest_drawdown"]
    assert body["best_sharpe_strategy"] in {r["strategy"] for r in body["rows"]}
    sharpes = [r["metrics"]["sharpe_ratio"] for r in body["rows"]]
    assert sharpes == sorted(sharpes, reverse=True)

    # CSV export remains safe and includes status.
    csv_resp = client.post(
        "/api/v1/backtest/compare-strategies/export.csv",
        json={"symbol": sid, "execution_mode": "stateful_event"},
    )
    assert csv_resp.status_code == 200
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert csv_resp.headers["cache-control"] == "no-store"
    assert csv_resp.text.lstrip("\ufeff").splitlines()[0].endswith(",status")


def test_compare_strategies_insufficient_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]
    bars = client.get(f"/api/v1/securities/{sid}/bars", params={"limit": 12}).json()["items"]
    assert len(bars) == 12

    resp = client.post(
        "/api/v1/backtest/compare-strategies",
        json={
            "symbol": sid,
            "start_date": bars[0]["trade_date"],
            "end_date": bars[-1]["trade_date"],
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["rows"]) == 5
    assert any(r["status"] == "insufficient_data" for r in body["rows"])
    # Insufficient rows are placed at the tail.
    statuses = [r["status"] for r in body["rows"]]
    assert statuses == sorted(statuses, key=lambda s: s != "ok")
    assert body["best_sharpe_strategy"] in {
        r["strategy"] for r in body["rows"] if r["status"] == "ok"
    }

    assert client.post("/api/v1/backtest/compare-strategies", json={}).status_code == 422
    bad_mode = client.post(
        "/api/v1/backtest/compare-strategies",
        json={"symbol": sid, "execution_mode": "invalid"},
    )
    assert bad_mode.status_code == 422
    bad_range = client.post(
        "/api/v1/backtest/compare-strategies",
        json={"symbol": sid, "start_date": "2026-06-01", "end_date": "2026-01-01"},
    )
    assert bad_range.status_code == 422
