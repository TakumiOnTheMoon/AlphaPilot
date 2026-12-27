"""F29: multi-portfolio comparison arena and factor Rank IC APIs."""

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


def test_arena_and_factor_ic_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    strategies = [
        {"name": "等权", "allocation_method": "equal_weight"},
        {"name": "逆波动", "allocation_method": "inverse_vol"},
        {"name": "最小方差", "allocation_method": "min_variance"},
        {"name": "风险平价", "allocation_method": "erc"},
    ]
    resp = client.post("/api/v1/portfolio/compare", json={"symbols": ids, "strategies": strategies})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["strategies"]) == 4
    assert all(len(s["curve"]) == len(body["dates"]) for s in body["strategies"])
    assert len(body["pairwise_win_rates"]) == 6
    assert resp.headers["cache-control"] == "no-store"

    too_many = client.post(
        "/api/v1/portfolio/compare",
        json={"symbols": ids, "strategies": strategies + [strategies[0]]},
    )
    assert too_many.status_code == 422

    rows = [
        {
            "factor_breakdown": {
                f: {"raw": v}
                for f, v in {
                    "trend_score": i,
                    "sharpe": 5 - i,
                    "annualized_volatility": i,
                    "max_drawdown": i,
                    "alpha": i,
                    "signal_confluence": i,
                }.items()
            },
            "fwd_return_20d": 0.01 * i,
        }
        for i in range(1, 6)
    ]
    ic = client.post("/api/v1/research/factors/ic", json={"rows": rows})
    assert ic.status_code == 200, ic.text
    ic_body = ic.json()
    assert ic_body["has_ic"] is True
    assert len(ic_body["factors"]) == 6
    by_f = {f["factor"]: f for f in ic_body["factors"]}
    assert by_f["trend_score"]["verdict"] == "effective"
    assert by_f["sharpe"]["verdict"] == "reversed"
    assert ic.headers["cache-control"] == "no-store"

    default_ic = client.post("/api/v1/research/factors/ic", json={})
    assert default_ic.status_code == 200
