"""F14: cross-sectional multi-factor scorecard API (zero side effects)."""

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


def test_factor_scorecard_default_watchlist_and_custom_weights():
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app.db.models import SymbolAnalyticsSnapshot, SystemRuntimeEvent
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:4]

    def _counts():
        with session_scope() as session:
            return (
                session.scalar(select(func.count()).select_from(SystemRuntimeEvent)) or 0,
                session.scalar(select(func.count()).select_from(SymbolAnalyticsSnapshot)) or 0,
            )

    before = _counts()
    resp = client.post(
        "/api/v1/research/factors/score",
        json={
            "symbols": ids,
            "weights": {"sharpe": 2.0, "signal_confluence": 1.0},
            "normalization": "minmax",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["scored_rows"]) == len(ids)
    assert body["normalization"] == "minmax"
    assert body["weights"]["sharpe"] == pytest.approx(2 / 3, abs=0.01)
    assert len(body["factor_coverage"]) == 6
    assert all(0.0 <= v <= 1.0 for v in body["factor_coverage"].values())
    scores = [r["total_score"] for r in body["scored_rows"]]
    assert scores == sorted(scores, reverse=True)
    assert all("factor_breakdown" in r for r in body["scored_rows"])
    assert _counts() == before  # zero side effects

    # Default watchlist pool (no symbols) also works.
    default = client.post("/api/v1/research/factors/score", json={})
    assert default.status_code == 200

    # All-zero custom weights -> 422.
    zero = client.post(
        "/api/v1/research/factors/score",
        json={"symbols": ids, "weights": {"sharpe": 0.0, "alpha": 0.0}},
    )
    assert zero.status_code == 422
    assert (zero.json().get("error") or zero.json()["detail"]["error"])[
        "code"
    ] == "validation_error"
