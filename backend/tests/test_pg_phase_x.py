"""Phase X PostgreSQL integration: 0020 benchmark fields + benchmark snapshot persistence."""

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


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_migration_0020_columns_present():
    from sqlalchemy import inspect

    from app.db.session import get_engine

    cols = {c["name"] for c in inspect(get_engine()).get_columns("symbol_analytics_snapshots")}
    assert {
        "benchmark_symbol",
        "alpha_annualized",
        "correlation_to_benchmark",
        "benchmark_window_days",
    } <= cols


def test_snapshot_with_benchmark_persists_and_is_idempotent():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    stock = next(i for i in items if i["security_type"] == "stock")
    sec_id = stock["security_id"]

    created = client.post(
        f"/api/v1/research/{sec_id}/analytics/snapshot",
        params={"benchmark_symbol": "000001"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["benchmark_symbol"] == "000001"
    assert body["benchmark_window_days"] is not None and body["benchmark_window_days"] >= 20
    assert body["correlation_to_benchmark"] is not None
    assert body["alpha_annualized"] is not None
    assert body["metrics_json"]["benchmark_symbol"] == "000001"

    # Idempotent upsert: same symbol + as_of_date updates in place (no duplicate row).
    again = client.post(
        f"/api/v1/research/{sec_id}/analytics/snapshot",
        params={"benchmark_symbol": "000001"},
    )
    assert again.status_code == 201, again.text
    assert again.json()["id"] == body["id"]

    # History supports asc/desc ordering and the new fields.
    hist = client.get(
        f"/api/v1/research/{sec_id}/analytics/history",
        params={"limit": 30, "order": "asc"},
    )
    assert hist.status_code == 200, hist.text
    hbody = hist.json()
    assert hbody["total"] >= 1
    item = next(it for it in hbody["items"] if it["id"] == body["id"])
    assert item["benchmark_symbol"] == "000001"
    assert item["correlation_to_benchmark"] is not None


def test_compare_strategies_api_and_csv_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec_id = next(i["security_id"] for i in items if i["security_type"] == "stock")

    resp = client.post("/api/v1/backtest/compare-strategies", json={"security_id": sec_id})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["execution_model"] == "stateless_target_weight"
    assert len(body["rows"]) == 5
    for row in body["rows"]:
        assert row["execution_model"] == "stateless_target_weight"
        assert row["caveat"]
        assert "sharpe_ratio" in row["metrics"]
    assert body["best_sharpe"] in {r["strategy"] for r in body["rows"]}

    # CSV export: UTF-8 BOM + header + 5 rows, formula-safe.
    csv_resp = client.post(
        "/api/v1/backtest/compare-strategies/export.csv", json={"security_id": sec_id}
    )
    assert csv_resp.status_code == 200, csv_resp.text
    assert csv_resp.headers["content-type"].startswith("text/csv")
    text = csv_resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = [ln for ln in text.lstrip("\ufeff").splitlines() if ln]
    assert lines[0].startswith("strategy,label,execution_model")
    assert len(lines) == 6  # header + 5 strategies

    # Unknown security -> 404.
    missing = client.post("/api/v1/backtest/compare-strategies", json={"security_id": 999999})
    assert missing.status_code == 404


def test_portfolio_mix_api_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sec_id = next(i["security_id"] for i in items if i["security_type"] == "stock")

    # Create two backtest runs to mix.
    run_ids = []
    for strategy, params in (
        ("MA_CROSS", {"fast_window": 3, "slow_window": 10}),
        ("MOMENTUM", {"lookback_window": 5, "threshold_pct": 1.0}),
    ):
        created = client.post(
            "/api/v1/backtest/runs",
            json={"security_id": sec_id, "strategy": strategy, "params": params},
        )
        assert created.status_code == 201, created.text
        run_ids.append(created.json()["id"])

    resp = client.post(
        "/api/v1/backtest/portfolio-mix",
        json={
            "items": [
                {"strategy": "MA_CROSS", "weight": 1, "run_id": run_ids[0]},
                {"strategy": "MOMENTUM", "weight": 1, "run_id": run_ids[1]},
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["weights"]["MA_CROSS"] == pytest.approx(0.5, abs=1e-5)
    assert body["weights"]["MOMENTUM"] == pytest.approx(0.5, abs=1e-5)
    labels = body["correlation_labels"]
    assert set(labels) == {"MA_CROSS", "MOMENTUM"}
    for name in labels:
        assert body["correlation_matrix"][name][name] == 1.0

    # All-zero weights -> 422.
    bad = client.post(
        "/api/v1/backtest/portfolio-mix",
        json={"items": [{"strategy": "MA_CROSS", "weight": 0, "run_id": run_ids[0]}]},
    )
    assert bad.status_code == 422

    # Missing returns + run_id -> 422.
    bad2 = client.post(
        "/api/v1/backtest/portfolio-mix",
        json={"items": [{"strategy": "MA_CROSS", "weight": 1}]},
    )
    assert bad2.status_code == 422
