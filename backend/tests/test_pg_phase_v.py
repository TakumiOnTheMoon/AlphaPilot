"""Phase V PostgreSQL integration: trade-review, custom screener weights and data-health."""

from __future__ import annotations

import os
from uuid import uuid4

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


def test_trade_review_api_monthly_buckets_and_streaks():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    sec_id = items[0]["security_id"]
    account = client.post(
        "/api/v1/accounts",
        json={"name": f"review-{uuid4().hex[:8]}", "currency": "CNY"},
    )
    assert account.status_code == 201, account.text
    account_id = account.json()["id"]

    def _tx(tx_type: str, qty: float, price: float, at: str, note: str = "") -> None:
        r = client.post(
            "/api/v1/ledger/transactions",
            json={
                "account_id": account_id,
                "security_id": sec_id,
                "tx_type": tx_type,
                "quantity": qty,
                "price": price,
                "business_time": at,
                "note": note,
            },
        )
        assert r.status_code == 201, r.text

    _tx("BUY", 100, 10.0, "2025-01-05T09:30:00+00:00")
    _tx("SELL", 100, 12.0, "2025-01-20T09:30:00+00:00")
    _tx("BUY", 100, 10.0, "2025-02-01T09:30:00+00:00")
    _tx("SELL", 100, 9.0, "2025-02-03T09:30:00+00:00")

    resp = client.get("/api/v1/portfolio/trade-review", params={"account_id": account_id})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["cost_basis_method"] == "fifo"
    assert body["closed_trade_count"] == 2
    assert body["max_consecutive_wins"] == 1 and body["max_consecutive_losses"] == 1
    assert body["max_win"] == pytest.approx(200.0, abs=1.0)
    assert body["max_loss"] == pytest.approx(-100.0, abs=1.0)
    assert body["profit_loss_ratio"] == pytest.approx(2.0, abs=0.1)
    assert [m["month"] for m in body["monthly"]] == ["2025-01", "2025-02"]
    assert body["monthly"][0]["trade_count"] == 1
    assert body["monthly"][1]["net_pnl"] == pytest.approx(-100.0, abs=1.0)
    buckets = {b["label"]: b for b in body["holding_buckets"]}
    assert buckets["11~30天"]["trade_count"] == 1
    assert buckets["1~3天"]["trade_count"] == 1
    assert "不构成投资建议" in body["note"]


def test_screener_custom_weights_and_preset_roundtrip():
    import json

    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    default = client.get("/api/v1/market/screener", params={"sort": "score"})
    assert default.status_code == 200, default.text
    assert default.json()["weights"] == {}

    custom = client.get(
        "/api/v1/market/screener",
        params={
            "sort": "score",
            "weights": json.dumps(
                {"momentum": 60, "trend": 20, "volume": 10, "low_volatility": 10}
            ),
        },
    )
    assert custom.status_code == 200, custom.text
    body = custom.json()
    assert body["weights"]["momentum"] == pytest.approx(0.6)
    assert body["weights"]["trend"] == pytest.approx(0.2)
    assert body["items"]
    for item in body["items"]:
        assert item["score"] is not None and 0 <= item["score"] <= 100

    invalid = client.get("/api/v1/market/screener", params={"weights": '{"momentum": -1}'})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["error"]["code"] == "validation_error"

    preset = client.post(
        "/api/v1/market/screener/presets",
        json={
            "name": f"custom-{uuid4().hex[:8]}",
            "filters_json": {"board": "MAIN"},
            "weights_json": {"momentum": 70, "trend": 20, "volume": 10, "low_volatility": 0},
        },
    )
    assert preset.status_code == 201, preset.text
    saved = preset.json()["weights_json"]
    assert saved["momentum"] == pytest.approx(0.7)
    assert saved["low_volatility"] == 0.0


def test_system_data_health_endpoint():
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app.db.models import AlertEvent, SyncJobRun
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    now = datetime.now(UTC)
    since = now - timedelta(days=7)
    with session_scope() as db:
        baseline_statuses = list(
            db.execute(select(SyncJobRun.status).where(SyncJobRun.started_at >= since))
            .scalars()
            .all()
        )
        baseline_alerts = (
            db.execute(
                select(func.count()).select_from(AlertEvent).where(AlertEvent.triggered_at >= since)
            ).scalar()
            or 0
        )
    statuses = [*baseline_statuses, "success", "failed"]
    success = statuses.count("success")
    failed = statuses.count("failed")
    expected_rate = round(success / (success + failed) * 100.0, 2)
    with session_scope() as db:
        db.add(
            SyncJobRun(
                job_name="daily_sync_pipeline",
                trigger_type="manual",
                status="success",
                started_at=now,
                finished_at=now,
                duration_ms=10,
            )
        )
        db.add(
            SyncJobRun(
                job_name="daily_sync_pipeline",
                trigger_type="manual",
                status="failed",
                started_at=now,
                finished_at=now,
                duration_ms=10,
                error_message="synthetic",
            )
        )
        db.add(
            AlertEvent(
                rule_name="行情同步异常",
                triggered_at=now,
                idempotency_key=f"phase-v-health-{now.timestamp()}",
                message="synthetic alert",
                evidence_refs=[],
            )
        )
    client = TestClient(app)
    resp = client.get("/api/v1/system/data-health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stock_count"] >= 15
    assert body["bar_count"] > 1000
    assert body["earliest_trade_date"] and body["latest_trade_date"]
    assert body["missing_trading_days"] == 0
    assert body["sync_success_rate_7d"] == pytest.approx(expected_rate)
    assert body["sync_success_count_7d"] == success
    assert body["sync_failed_count_7d"] == failed
    assert body["alert_hits_7d"] == baseline_alerts + 1
    assert body["status"] == ("healthy" if expected_rate >= 80 else "attention")
    if expected_rate < 80:
        assert "同步成功率低于 80%" in " ".join(body["reasons"])
