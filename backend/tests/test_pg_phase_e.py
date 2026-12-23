"""Phase E PostgreSQL integration tests (migration 0005, rules CRUD, evaluation, MCP)."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, select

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


def test_migration_0005_roundtrip():
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0004_ai_evidence")
    tables = set(inspect(get_engine()).get_table_names())
    assert "alert_rules" not in tables and "alert_events" not in tables

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert {"alert_rules", "alert_events"} <= set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("alert_events")}
    assert {
        "rule_id",
        "rule_name",
        "security_id",
        "triggered_at",
        "business_time",
        "disclosed_at",
        "idempotency_key",
        "message",
        "evidence_refs",
        "channel",
        "is_read",
        "read_at",
    } <= cols


def _sec_id(client) -> int:
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    return client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]


def test_rules_crud_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    sid = _sec_id(client)
    name = f"高价提醒-{uuid4().hex[:6]}"
    created = client.post(
        "/api/v1/alerts/rules",
        json={
            "name": name,
            "security_id": sid,
            "rule_type": "PRICE_ABOVE",
            "params": {"threshold": 1.0},
        },
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    assert (
        client.post(
            "/api/v1/alerts/rules",
            json={
                "name": name,
                "security_id": sid,
                "rule_type": "PRICE_ABOVE",
                "params": {"threshold": 1.0},
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/alerts/rules",
            json={
                "name": f"注入-{uuid4().hex[:6]}",
                "security_id": sid,
                "rule_type": "PRICE_ABOVE",
                "params": {"threshold": 1, "code": "os.system('x')"},
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/alerts/rules",
            json={
                "name": f"缺标的-{uuid4().hex[:6]}",
                "rule_type": "PRICE_ABOVE",
                "params": {"threshold": 1},
            },
        ).status_code
        == 422
    )

    disabled = client.patch(
        f"/api/v1/alerts/rules/{rid}", json={"enabled": False, "params": {"threshold": 2.5}}
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert disabled.json()["params"] == {"threshold": 2.5}

    rules = client.get("/api/v1/alerts/rules").json()
    assert any(r["id"] == rid for r in rules)
    assert client.delete(f"/api/v1/alerts/rules/{rid}").status_code == 200
    assert all(r["id"] != rid for r in client.get("/api/v1/alerts/rules").json())


def test_evaluate_persists_events_job_runs_and_read():
    from fastapi.testclient import TestClient

    from app.db.models import AlertEvent, JobRun
    from app.db.session import session_scope
    from app.main import app

    client = TestClient(app)
    sid = _sec_id(client)
    name = f"扫描规则-{uuid4().hex[:6]}"
    created = client.post(
        "/api/v1/alerts/rules",
        json={
            "name": name,
            "security_id": sid,
            "rule_type": "PRICE_ABOVE",
            "params": {"threshold": 1.0},
            "cooldown_minutes": 0,
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]

    idem = f"eval-{uuid4().hex}"
    first = client.post("/api/v1/alerts/evaluate", json={"idempotency_key": idem})
    assert first.status_code == 200, first.text
    assert first.json()["job_status"] == "success"
    assert first.json()["triggered"] >= 1
    assert first.json()["rules_scanned"] >= 1

    events = client.get("/api/v1/alerts/events", params={"rule_id": rid, "is_read": False}).json()
    assert events["total"] >= 1
    ev = events["items"][0]
    assert ev["rule_name"] == name
    assert ev["channel"] == "in_app"
    assert ev["evidence_refs"] and ev["evidence_refs"][0]["table"] == "market_bars"
    assert ev["evidence_refs"][0]["disclosed_at"] is not None

    read = client.post(f"/api/v1/alerts/events/{ev['id']}/read")
    assert read.status_code == 200
    assert read.json()["is_read"] is True and read.json()["read_at"] is not None
    assert (
        client.get("/api/v1/alerts/events", params={"rule_id": rid, "is_read": True}).json()[
            "total"
        ]
        >= 1
    )

    replay = client.post("/api/v1/alerts/evaluate", json={"idempotency_key": idem})
    assert replay.json()["job_status"] == "skipped"
    with session_scope() as session:
        assert (
            session.scalar(
                select(func.count()).select_from(JobRun).where(JobRun.idempotency_key == idem)
            )
            == 1
        )
        assert (
            session.scalar(
                select(func.count()).select_from(AlertEvent).where(AlertEvent.rule_id == rid)
            )
            == 1
        )

    # Deleting rule configuration keeps historical event with rule_name snapshot.
    assert client.delete(f"/api/v1/alerts/rules/{rid}").status_code == 200
    assert client.get("/api/v1/alerts/events", params={"rule_id": rid}).json()["total"] == 0
    with session_scope() as session:
        stored = session.get(AlertEvent, ev["id"])
        assert stored is not None and stored.rule_name == name


def test_mcp_get_alert_events_readonly():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    tools = client.get("/api/v1/mcp/tools").json()
    names = {t["name"] for t in tools["tools"]}
    assert "get_alert_events" in names
    assert all(t["read_only"] and t["side_effects"] == "none" for t in tools["tools"])
    assert not any("rule" in n and ("create" in n or "delete" in n or "update" in n) for n in names)

    res = client.post(
        "/api/v1/mcp/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_alert_events", "arguments": {"limit": 10}},
        },
    )
    assert res.status_code == 200
    assert "error" not in res.json()
    payload = res.json()["result"]["content"][0]["json"]
    assert payload["limit"] == 10 and isinstance(payload["items"], list)
