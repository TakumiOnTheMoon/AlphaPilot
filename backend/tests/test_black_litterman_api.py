"""F27: Black-Litterman view blending API."""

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


def test_black_litterman_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    syms = [str(i) for i in ids]
    base = {"symbols": ids, "prior_method": "equal_weight"}
    plain = client.post("/api/v1/portfolio/black-litterman", json=base)
    assert plain.status_code == 200, plain.text
    body = plain.json()
    assert set(body["implied_returns"]) == set(syms)
    assert all(abs(v) < 1e-9 for v in body["weight_deltas"].values())
    assert body["expected_volatility"] > 0
    assert plain.headers["cache-control"] == "no-store"

    views = [
        {"kind": "absolute", "symbol": syms[0], "expected_return": 15.0, "confidence": 0.8},
        {
            "kind": "relative",
            "outperform": syms[0],
            "underperform": syms[1],
            "expected_return": 4.0,
            "confidence": 0.7,
        },
    ]
    blended = client.post("/api/v1/portfolio/black-litterman", json={**base, "views": views})
    assert blended.status_code == 200, blended.text
    out = blended.json()
    assert any(abs(out["posterior_returns"][s] - out["implied_returns"][s]) > 1e-3 for s in syms)
    assert abs(sum(out["posterior_weights"].values()) - 1.0) < 1e-4
    assert abs(sum(out["weight_deltas"].values())) < 1e-4

    bad = client.post(
        "/api/v1/portfolio/black-litterman",
        json={**base, "views": [{"kind": "absolute", "symbol": "UNKNOWN", "expected_return": 10}]},
    )
    assert bad.status_code == 422
