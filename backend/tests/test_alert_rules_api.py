"""F24: sentinel alert rules dry-run API and optional auto-sync hook."""

from __future__ import annotations

import os
from datetime import UTC, datetime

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
def _reset_state():
    from app.core.config import get_settings
    from app.services.quote_abstractions import get_alert_cooldown_store

    get_settings.cache_clear()
    get_alert_cooldown_store().clear()
    yield
    get_settings.cache_clear()
    get_alert_cooldown_store().clear()


def test_sentinel_dry_run_zero_side_effects_and_hook_dedupe(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import alert_rules
    from app.core.config import get_settings
    from app.db.models import AlertEvent
    from app.db.session import session_scope
    from app.main import app
    from app.services.notifications.channels import DeliveryResult

    client = TestClient(app)
    cfg = client.get("/api/v1/system/diagnostics/config")
    assert cfg.status_code == 200
    assert cfg.json()["alert_rules_auto_dispatch_enabled"] is False

    before_events = 0
    with session_scope() as session:
        before_events = session.query(AlertEvent).count()
    resp = client.post(
        "/api/v1/alerts/sentinel/evaluate",
        json={
            "symbols": [],
            "drift_threshold": 0.05,
            "prev_regime": "bull_low_vol",
            "current_regime": "bear_high_vol",
            "confluence_count": 5,
            "prev_confluence_count": 2,
            "drawdown": 0.2,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["evaluated_count"] == 0
    assert {t["rule_id"] for t in body["triggers"]} == {
        "regime_shift",
        "confluence_surge",
        "drawdown_breach",
    }
    assert "哨兵预警摘要" in body["markdown_summary"]
    assert all(not c["cooling_down"] for c in body["cooldown_status"])
    assert resp.headers["cache-control"] == "no-store"
    with session_scope() as session:
        assert session.query(AlertEvent).count() == before_events

    # Default off: hook does nothing.
    with session_scope() as session:
        assert alert_rules.run_post_sync_sentinel_hook(session)["status"] == "disabled"

    # Enabled: cooldown dedupe + mocked dispatch.
    monkeypatch.setenv("AUTO_SYNC_ENABLED", "true")
    monkeypatch.setenv("ALERT_RULES_AUTO_DISPATCH_ENABLED", "true")
    get_settings.cache_clear()
    sent: list[str] = []
    monkeypatch.setattr(
        "app.services.notifications.channels.dispatch_notification",
        lambda msg, **kw: (
            sent.append(msg.title) or [DeliveryResult(channel="feishu", ok=True, status_code=200)]
        ),
    )
    now = datetime(2026, 12, 27, 8, 0, tzinfo=UTC)
    override = alert_rules.SentinelEvalRequest(
        symbols=[],
        prev_regime="bull_low_vol",
        current_regime="bear_high_vol",
        confluence_count=5,
        prev_confluence_count=2,
        drawdown=0.2,
    )
    with session_scope() as session:
        first = alert_rules.run_post_sync_sentinel_hook(session, now=now, payload=override)
        assert first["status"] == "sent" and first["trigger_count"] >= 3
        second = alert_rules.run_post_sync_sentinel_hook(session, now=now, payload=override)
        assert second["status"] == "skipped"
    assert len(sent) == 1
