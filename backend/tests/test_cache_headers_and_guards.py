"""A06: Cache-Control header policy and unified 422 batch/compute limit guards."""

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


def test_resolve_cache_control_policy():
    from app.services.cache_headers import (
        CACHE_READONLY_VALUE,
        NO_STORE_VALUE,
        resolve_cache_control,
    )

    assert (
        resolve_cache_control("GET", "/api/v1/system/diagnostics/config", 200)
        == CACHE_READONLY_VALUE
    )
    assert (
        resolve_cache_control("GET", "/api/v1/research/analytics/leaderboard", 200)
        == CACHE_READONLY_VALUE
    )
    assert (
        resolve_cache_control("GET", "/api/v1/research/1/analytics/diff", 200)
        == CACHE_READONLY_VALUE
    )
    # Error responses are never cached.
    assert resolve_cache_control("GET", "/api/v1/research/analytics/leaderboard", 422) is None
    # Sensitive / dynamic endpoints never store.
    assert (
        resolve_cache_control("GET", "/api/v1/research/analytics/leaderboard/export.csv", 200)
        == NO_STORE_VALUE
    )
    assert resolve_cache_control("POST", "/api/v1/research/alerts/dry-run", 200) == NO_STORE_VALUE
    assert resolve_cache_control("GET", "/health/live", 200) == NO_STORE_VALUE
    assert resolve_cache_control("GET", "/health/ready", 503) == NO_STORE_VALUE


def test_cache_headers_on_live_endpoints():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]
    assert client.post(f"/api/v1/research/{sid}/analytics/snapshot").status_code == 201

    for path in (
        "/api/v1/system/diagnostics/config",
        "/api/v1/research/analytics/leaderboard",
        f"/api/v1/research/{sid}/analytics/diff",
    ):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text)
        assert r.headers["cache-control"] == "private, max-age=15", path

    for path in (
        "/api/v1/research/analytics/leaderboard/export.csv",
        "/health/live",
        "/health/ready",
    ):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text)
        assert r.headers["cache-control"] == "no-store", path

    dry = client.post("/api/v1/research/alerts/dry-run", json={})
    assert dry.status_code == 200
    assert dry.headers["cache-control"] == "no-store"

    # Non-200 responses on cacheable paths must not carry max-age.
    bad = client.get("/api/v1/research/analytics/leaderboard", params={"sort_by": "invalid"})
    assert bad.status_code == 422
    assert "max-age" not in bad.headers.get("cache-control", "")


def _err(resp):
    body = resp.json()
    return body.get("error") or body.get("detail", {}).get("error", {})


def test_batch_guards_return_structured_422():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    overflow = [1] * 21

    batch_stress = client.post(
        "/api/v1/research/risk/stress-test/batch", json={"symbols": overflow}
    )
    assert batch_stress.status_code == 422
    err = _err(batch_stress)
    assert err["code"] == "batch_limit_exceeded"
    assert err["detail"]["max_items"] == 20

    batch_snapshots = client.post(
        "/api/v1/research/snapshots/batch", json={"symbols": overflow, "dry_run": True}
    )
    assert batch_snapshots.status_code == 422
    assert _err(batch_snapshots)["code"] == "batch_limit_exceeded"

    dry_run = client.post("/api/v1/research/alerts/dry-run", json={"symbols": overflow})
    assert dry_run.status_code == 422
    assert _err(dry_run)["code"] == "batch_limit_exceeded"

    grid = client.post(
        "/api/v1/backtest/grid-search",
        json={
            "security_id": 1,
            "strategy": "MA_CROSS",
            "in_sample_ratio": 0.7,
            "param_grid": {"fast_window": [3, 4, 5, 6, 7], "slow_window": [10, 12, 14, 16, 18, 20]},
        },
    )
    assert grid.status_code == 422
    assert _err(grid)["code"] == "batch_limit_exceeded"
