"""F18: portfolio stress scenarios, Markdown report and rebalance CSV export."""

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


def _dates(n: int) -> list[str]:
    from datetime import date, timedelta

    start = date(2025, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def test_stress_scenarios_math():
    from app.domain.portfolio_stress import run_portfolio_stress_test

    n = 80
    dates = _dates(n)
    a = [100.0 * (1.001**i) for i in range(n)]
    b = [100.0 * (0.995**i) for i in range(n)]
    out = run_portfolio_stress_test(dates, [a, b], ["A", "B"], {"A": 0.5, "B": 0.5})
    by_key = {s["scenario"]: s for s in out["scenarios"]}
    assert set(by_key) == {
        "market_crash_10",
        "market_crash_20",
        "vol_spike_2x",
        "worst_historical_20d",
    }
    assert by_key["market_crash_10"]["estimated_return_pct"] == -10.0
    assert by_key["market_crash_20"]["estimated_return_pct"] == -20.0
    vol = by_key["vol_spike_2x"]
    assert vol["spike_annualized_vol_pct"] > vol["annualized_vol_pct"] > 0
    assert vol["spike_var_95_daily_pct"] > vol["var_95_daily_pct"] > 0
    assert vol["spike_var_95_daily_pct"] == pytest.approx(
        1.645 * vol["spike_var_95_daily_pct"] / 1.645
    )
    worst = by_key["worst_historical_20d"]
    assert worst["estimated_return_pct"] <= 0
    assert worst["period"]["start"] and worst["period"]["end"]
    with pytest.raises(ValueError):
        run_portfolio_stress_test(dates, [a, b], ["A", "B"], {"A": 0, "B": 0})


@pytest.mark.integration
@pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available")
def test_portfolio_stress_and_exports_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 15}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    payload = {"symbols": ids}

    stress = client.post("/api/v1/portfolio/stress-test", json=payload)
    assert stress.status_code == 200, stress.text
    assert stress.headers["cache-control"] == "no-store"
    assert len(stress.json()["scenarios"]) == 4

    md = client.post("/api/v1/portfolio/report/export.md", json=payload)
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert md.headers["cache-control"] == "no-store"
    text = md.text
    for section in (
        "## 1. 资产池与参数",
        "## 2. 核心绩效对比",
        "## 3. Top 3 回撤区间",
        "## 4. Walk-Forward 摘要",
        "## 5. 压力测试",
    ):
        assert section in text
    assert "研究模拟用途，不构成投资建议" in text

    csv_resp = client.post("/api/v1/portfolio/rebalance/export.csv", json=payload)
    assert csv_resp.status_code == 200
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert csv_resp.headers["cache-control"] == "no-store"
    lines = csv_resp.text.lstrip("\ufeff").splitlines()
    assert lines[0] == "date,turnover,cost_pct,pre_weights,target_weights"
    assert len(lines) >= 2
