"""F26: periodic review report preview, export and dispatch API."""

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


def test_periodic_report_preview_export_and_dispatch(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import reports
    from app.main import app
    from app.services.notifications.channels import DeliveryResult
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]

    resp = client.post(
        "/api/v1/reports/periodic/preview", json={"period": "weekly", "symbols": ids}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "周报" in body["title"]
    assert "周期概览" in body["markdown_report"]
    assert "不构成投资建议" in body["markdown_report"]
    assert body["dispatch_results"] == []
    assert resp.headers["cache-control"] == "no-store"

    md = client.post(
        "/api/v1/reports/periodic/export.md", json={"period": "monthly", "symbols": ids}
    )
    assert md.status_code == 200
    assert "text/markdown" in md.headers["content-type"]
    assert "attachment" in md.headers["content-disposition"]
    assert "月报" in md.text
    assert md.headers["cache-control"] == "no-store"

    monkeypatch.setattr(
        reports,
        "dispatch_notification",
        lambda msg, **kw: [DeliveryResult(channel="feishu", ok=True, status_code=200)],
    )
    dispatched = client.post(
        "/api/v1/reports/periodic/preview",
        json={"period": "weekly", "symbols": ids, "dispatch_channels": ["feishu"]},
    )
    assert dispatched.status_code == 200
    assert dispatched.json()["dispatch_results"][0]["ok"] is True

    bad = client.post(
        "/api/v1/reports/periodic/preview",
        json={"period": "weekly", "symbols": ids, "dispatch_channels": ["unknown"]},
    )
    assert bad.status_code == 422
