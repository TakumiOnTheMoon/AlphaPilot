"""F15: factor quantile validation & scorecard CSV export."""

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


def _rows(n: int) -> list[dict]:
    return [
        {
            "symbol": f"S{i}",
            "total_score": float(i),
            "passed_filters": True,
            "recent_return_pct": float(i - 3),
            "factor_breakdown": {
                "sharpe": {"raw": float(i) / 10},
                "max_drawdown": {"raw": 5.0 + i},
            },
        }
        for i in range(n)
    ]


def test_quantile_validation_groups_and_insufficient():
    from app.domain.factor_engine import compute_factor_quantile_validation

    result = compute_factor_quantile_validation(_rows(9))
    assert result["has_validation"] is True
    assert [g["group"] for g in result["groups"]] == ["Top", "Mid", "Bottom"]
    assert [g["count"] for g in result["groups"]] == [3, 3, 3]
    assert result["top_vs_bottom_spread_pct"] == pytest.approx(6.0, abs=0.01)
    assert result["groups"][0]["avg_sharpe"] > result["groups"][-1]["avg_sharpe"]

    short = compute_factor_quantile_validation(_rows(3))
    assert short["has_validation"] is False
    assert short["reason"] and short["groups"] == []
    assert short["top_vs_bottom_spread_pct"] is None


def test_factor_validate_and_export_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 15}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:8]
    assert len(ids) == 8

    valid = client.post("/api/v1/research/factors/validate", json={"symbols": ids})
    assert valid.status_code == 200, valid.text
    body = valid.json()
    assert body["has_validation"] is True
    assert [g["group"] for g in body["groups"]] == ["Top", "Mid", "Bottom"]
    assert body["top_vs_bottom_spread_pct"] is not None

    short = client.post("/api/v1/research/factors/validate", json={"symbols": ids[:2]})
    assert short.status_code == 200
    assert short.json()["has_validation"] is False

    csv_resp = client.post("/api/v1/research/factors/export.csv", json={"symbols": ids})
    assert csv_resp.status_code == 200
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert csv_resp.headers["cache-control"] == "no-store"
    lines = csv_resp.text.lstrip("\ufeff").splitlines()
    assert len(lines) == 9
    assert lines[0].startswith("rank,symbol,total_score,passed_filters,")
    assert "trend_score_raw" in lines[0] and "signal_confluence_score" in lines[0]


def test_factor_csv_formula_injection_guard(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import factors
    from app.api.schemas import FactorScoreResponse, FactorScoreRowOut
    from app.main import app

    def _hostile(db, payload):
        return FactorScoreResponse(
            scored_rows=[
                FactorScoreRowOut(symbol="=SUM(1+1)", total_score=1.0, passed_filters=True)
            ],
            notice="test",
        )

    monkeypatch.setattr(factors, "score_factor_request", _hostile)
    client = TestClient(app)
    resp = client.post("/api/v1/research/factors/export.csv", json={})
    assert resp.status_code == 200
    assert "'=SUM(1+1)" in resp.text
