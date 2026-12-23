"""Phase D PostgreSQL integration tests (migration 0004, evidence notes, read-only MCP)."""

from __future__ import annotations

import os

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


def test_migration_0004_roundtrip():
    from alembic.config import Config

    from alembic import command
    from app.db.session import get_engine

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0003_portfolio_ledger")
    assert "ai_research_notes" not in inspect(get_engine()).get_table_names()

    command.upgrade(cfg, "head")
    insp = inspect(get_engine())
    assert "ai_research_notes" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("ai_research_notes")}
    assert {
        "id",
        "security_id",
        "query_params",
        "as_of",
        "provider",
        "model",
        "prompt_version",
        "input_snapshot",
        "data_snapshot",
        "summary",
        "evidence_refs",
        "output",
        "status",
        "captured_at",
    } <= cols


def _sec_id(client) -> int:
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    return client.get("/api/v1/securities", params={"q": "600000"}).json()["items"][0][
        "security_id"
    ]


def test_ai_brief_and_notes_persistence():
    from fastapi.testclient import TestClient

    from app.db.models import AiResearchNote
    from app.db.session import session_scope
    from app.main import app

    client = TestClient(app)
    sid = _sec_id(client)
    r = client.post(
        "/api/v1/ai/brief",
        json={"security_id": sid, "as_of": "2026-06-30T17:00:00+08:00", "persist": True},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["note_id"] is not None
    brief = body["brief"]
    assert brief["data_source"] == "mock"
    assert brief["generation_mode"] == "deterministic_mock"
    assert brief["statements"]
    assert all(len(st["evidence_refs"]) >= 1 for st in brief["statements"])
    for ref in brief["evidence_refs"]:
        assert ref["table"] in {"market_bars", "ledger_transactions"}
        assert "quality_status" in ref
        if ref["table"] == "market_bars":
            assert ref["source"] == "mock"
            assert ref["disclosed_at"] <= "2026-06-30T17:00:00+08:00"

    with session_scope() as session:
        note = session.get(AiResearchNote, body["note_id"])
        assert note is not None
        assert note.provider == "deterministic_mock"
        assert note.evidence_refs and note.output

    notes = client.get("/api/v1/ai/notes", params={"security_id": sid})
    assert notes.status_code == 200
    items = notes.json()
    assert any(n["id"] == body["note_id"] for n in items)
    saved = next(n for n in items if n["id"] == body["note_id"])
    assert saved["code"] == "600000"
    assert saved["statements"] and saved["evidence_refs"]

    # persist=False must not create an audit note.
    before = client.get("/api/v1/ai/notes").json()
    ephemeral = client.post("/api/v1/ai/brief", json={"security_id": sid, "persist": False})
    assert ephemeral.status_code == 200 and ephemeral.json()["note_id"] is None
    assert len(client.get("/api/v1/ai/notes").json()) == len(before)


def test_ai_brief_as_of_no_future_data():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    sid = _sec_id(client)
    full = client.post("/api/v1/ai/brief", json={"security_id": sid, "persist": False}).json()[
        "brief"
    ]
    early = client.post(
        "/api/v1/ai/brief",
        json={"security_id": sid, "as_of": "2025-01-01T00:00:00Z", "persist": False},
    ).json()["brief"]
    assert len(early["evidence_refs"]) < len(full["evidence_refs"])
    assert early["statements"] == []
    assert "暂无可用数据" in early["summary"]


def test_mcp_tools_and_jsonrpc_readonly():
    from fastapi.testclient import TestClient

    from app.db.models import AiResearchNote, LedgerTransaction, WatchlistItem
    from app.db.session import session_scope
    from app.main import app

    client = TestClient(app)
    sid = _sec_id(client)
    tools = client.get("/api/v1/mcp/tools")
    assert tools.status_code == 200
    tbody = tools.json()
    assert tbody["read_only"] is True and tbody["no_trading"] is True and tbody["no_shell"] is True
    assert {t["name"] for t in tbody["tools"]} == {
        "get_market_overview",
        "search_securities",
        "get_security_bars",
        "get_portfolio_positions",
        "build_evidence_brief",
        "get_alert_events",
        "get_backtest_runs",
    }
    assert all(t["read_only"] and t["side_effects"] == "none" for t in tbody["tools"])

    def rpc(method: str, params: dict | None = None):
        return client.post(
            "/api/v1/mcp/rpc",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        )

    listed = rpc("tools/list")
    assert listed.status_code == 200
    assert listed.json()["result"]["read_only"] is True

    calls = [
        ("get_market_overview", {}),
        ("search_securities", {"q": "600000", "limit": 999}),
        ("get_security_bars", {"security_id": sid, "as_of": "2026-06-30T17:00:00+08:00"}),
        ("get_portfolio_positions", {}),
        ("build_evidence_brief", {"security_id": sid, "as_of": "2026-06-30T17:00:00+08:00"}),
        ("get_alert_events", {}),
        ("get_backtest_runs", {}),
    ]

    # No MCP call may write to any table (compare counts before/after).
    def counts() -> tuple[int, int, int]:
        with session_scope() as session:
            return (
                session.scalar(select(func.count()).select_from(AiResearchNote)) or 0,
                session.scalar(select(func.count()).select_from(LedgerTransaction)) or 0,
                session.scalar(select(func.count()).select_from(WatchlistItem)) or 0,
            )

    before_counts = counts()
    for name, args in calls:
        res = rpc("tools/call", {"name": name, "arguments": args})
        assert res.status_code == 200, (name, res.text)
        assert "error" not in res.json(), (name, res.text)
        payload = res.json()["result"]["content"][0]["json"]
        assert isinstance(payload, (dict, list))

    for forbidden in (
        "create_ledger_transaction",
        "delete_account",
        "run_shell",
        "write_file",
        "place_order",
    ):
        denied = rpc("tools/call", {"name": forbidden, "arguments": {}})
        assert denied.status_code == 200
        assert denied.json()["error"]["code"] == -32601

    assert counts() == before_counts
