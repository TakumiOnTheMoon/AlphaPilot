"""DB-free unit tests for evidence chain and point-in-time guards (Phase D / ADR-0008)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.evidence import (
    BarSnapshot,
    EvidenceRef,
    PositionSnapshot,
    ResearchBrief,
    SecuritySnapshot,
    build_research_brief,
    ref_from_bar,
)

T0 = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)
SEC = SecuritySnapshot(security_id=1, code="600000", name="浦发银行(MOCK)", exchange="SH")


def bar(
    idx: int, day: int, close: float, *, disclosed_offset_hours: int = 17, quality: str = "ok"
) -> BarSnapshot:
    business_time = date(2026, 6, 1) + timedelta(days=day)
    disclosed = datetime.combine(business_time, datetime.min.time(), tzinfo=UTC) + timedelta(
        hours=disclosed_offset_hours
    )
    return BarSnapshot(
        id=idx,
        business_time=business_time,
        disclosed_at=disclosed,
        captured_at=disclosed,
        open=close - 0.2,
        high=close + 0.3,
        low=close - 0.4,
        close=close,
        source="mock",
        source_version="mock-v1",
        revision=idx,
        quality_status=quality,
    )


def test_evidence_ref_required_fields():
    ref = ref_from_bar(bar(1, 0, 10.0), "close")
    assert ref.table == "market_bars"
    assert ref.record_id == 1
    assert ref.source == "mock"
    assert ref.source_version == "mock-v1"
    assert ref.revision == 1
    assert ref.business_time == date(2026, 6, 1)
    assert ref.disclosed_at is not None
    assert ref.quality_status == "ok"
    assert ref.field == "close"
    with pytest.raises(ValueError):
        EvidenceRef(table="market_bars", record_id=1)  # source required


def test_as_of_strictly_prevents_future_bars():
    bars = [bar(1, 0, 10), bar(2, 1, 12), bar(3, 2, 15)]
    as_of = datetime(2026, 6, 2, 10, 0, tzinfo=UTC)  # before day-1 disclosure at 17:00
    brief = build_research_brief(
        SEC, bars, as_of=as_of, generated_at=datetime(2026, 7, 1, tzinfo=UTC)
    )
    assert brief.as_of == as_of
    assert brief.generation_mode == "deterministic_mock"
    assert brief.data_source == "mock"
    assert {r.record_id for r in brief.evidence_refs} == {1}
    assert all(r.disclosed_at <= as_of for r in brief.evidence_refs if r.disclosed_at)
    assert all(r.business_time <= as_of.date() for r in brief.evidence_refs if r.business_time)
    assert "10.00" in brief.summary
    assert "12.00" not in brief.summary


def test_every_statement_has_evidence_and_quality_warning():
    bars = [bar(1, 0, 10), bar(2, 1, 11, quality="suspicious")]
    brief = build_research_brief(SEC, bars, generated_at=datetime(2026, 7, 1, tzinfo=UTC))
    assert isinstance(brief, ResearchBrief)
    assert brief.statements
    assert all(len(st.evidence_refs) >= 1 for st in brief.statements)
    warnings = [st for st in brief.statements if st.kind == "warning"]
    assert warnings and "suspicious" in warnings[0].text
    assert any(r.quality_status == "suspicious" for r in warnings[0].evidence_refs)


def test_position_exposure_binds_ledger_refs():
    bars = [bar(1, 0, 10)]
    pos = PositionSnapshot(
        security_id=1,
        quantity=100,
        avg_cost=10.05,
        total_cost=1005,
        unrealized_pnl=-5,
        evidence_tx_ids=[11, 12],
    )
    brief = build_research_brief(
        SEC, bars, positions=[pos], generated_at=datetime(2026, 7, 1, tzinfo=UTC)
    )
    pos_st = next(st for st in brief.statements if st.kind == "position")
    assert "1005.00" in pos_st.text
    assert {r.record_id for r in pos_st.evidence_refs if r.table == "ledger_transactions"} == {
        11,
        12,
    }


def test_empty_brief_when_no_disclosed_data():
    bars = [bar(1, 0, 10)]
    as_of = datetime(2026, 5, 1, tzinfo=UTC)
    brief = build_research_brief(
        SEC, bars, as_of=as_of, generated_at=datetime(2026, 7, 1, tzinfo=UTC)
    )
    assert brief.statements == []
    assert brief.evidence_refs == []
    assert "暂无可用数据" in brief.summary
    assert brief.uncertainties


def test_mcp_read_only_whitelist_blocks_writes_shell_and_files():
    from app.mcp.registry import (
        ALLOWED_TOOL_NAMES,
        READ_ONLY_TOOLS,
        SAFETY_BOUNDARY,
        MCPWhitelistError,
        validate_tool_call,
    )
    from app.mcp.tools import handle_jsonrpc

    assert ALLOWED_TOOL_NAMES == {
        "get_market_overview",
        "search_securities",
        "get_security_bars",
        "get_portfolio_positions",
        "build_evidence_brief",
        "get_alert_events",
        "get_backtest_runs",
    }
    assert all(d.read_only and d.side_effects == "none" for d in READ_ONLY_TOOLS.values())
    assert "Shell" in SAFETY_BOUNDARY
    for forbidden in (
        "create_ledger_transaction",
        "reverse_transaction",
        "delete_account",
        "add_watchlist_item",
        "run_shell",
        "write_file",
        "place_order",
    ):
        with pytest.raises(MCPWhitelistError, match="not in the read-only whitelist"):
            validate_tool_call(forbidden, {})
        rpc = handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": forbidden, "arguments": {}},
            },
            None,  # type: ignore[arg-type]
        )
        assert rpc["error"]["code"] == -32601

    assert (
        validate_tool_call("search_securities", {"limit": 999}).input_schema["properties"]["limit"][
            "maximum"
        ]
        == 200
    )
    with pytest.raises(MCPWhitelistError):
        validate_tool_call("get_security_bars", {"security_id": 1, "shell": "rm -rf"})

    listed = handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, None)  # type: ignore[arg-type]
    assert listed["result"]["read_only"] is True
    assert len(listed["result"]["tools"]) == 7
