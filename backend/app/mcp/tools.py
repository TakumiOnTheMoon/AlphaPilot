"""Read-only MCP tool executor and JSON-RPC 2.0 adapter (Phase D / ADR-0008)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import alerts, backtest, ledger, research
from app.core.logging import get_logger
from app.db.enums import TransactionType
from app.db.models import LedgerTransaction, MarketBar, SecurityMaster
from app.domain.evidence import (
    BarSnapshot,
    PositionSnapshot,
    ResearchBrief,
    SecuritySnapshot,
    build_research_brief,
)
from app.mcp.registry import (
    ALLOWED_TOOL_NAMES,
    READ_ONLY_TOOLS,
    SAFETY_BOUNDARY,
    MCPWhitelistError,
    validate_tool_call,
)
from app.providers.ai import DeterministicEvidenceProvider

logger = get_logger(__name__)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def parse_as_of(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error(422, "validation_error", f"invalid as_of: {value}") from exc
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _position_snapshots(
    db: Session, security_id: int, account_id: int | None
) -> list[PositionSnapshot]:
    try:
        portfolio = ledger.derived_positions(account_id=account_id, db=db)
    except HTTPException:
        return []
    pos = next((p for p in portfolio.positions if p.security_id == security_id), None)
    if pos is None:
        return []
    stmt = select(LedgerTransaction.id).where(
        LedgerTransaction.security_id == security_id,
        LedgerTransaction.tx_type != TransactionType.REVERSAL.value,
        LedgerTransaction.reverses_tx_id.is_(None),
    )
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    tx_ids = list(db.execute(stmt.order_by(LedgerTransaction.id)).scalars().all())
    return [
        PositionSnapshot(
            security_id=pos.security_id,
            quantity=pos.quantity,
            avg_cost=pos.avg_cost,
            total_cost=pos.total_cost,
            unrealized_pnl=pos.unrealized_pnl,
            evidence_tx_ids=tx_ids,
        )
    ]


def build_evidence_snapshot(
    db: Session,
    security_id: int,
    as_of: datetime | None = None,
    account_id: int | None = None,
) -> ResearchBrief:
    """Pure read-only evidence brief builder shared by REST API and MCP tool."""
    sec = db.get(SecurityMaster, security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {security_id} not found")
    rows = (
        db.execute(
            select(MarketBar)
            .where(
                MarketBar.security_id == security_id,
                MarketBar.adjust_type == "none",
                MarketBar.is_conflict.is_(False),
                MarketBar.disclosed_at.is_not(None),
            )
            .order_by(MarketBar.trade_date, MarketBar.id)
        )
        .scalars()
        .all()
    )
    bars = [
        BarSnapshot(
            id=b.id,
            business_time=b.business_time,
            disclosed_at=b.disclosed_at,
            captured_at=b.captured_at,
            open=b.open,
            high=b.high,
            low=b.low,
            close=b.close,
            source=b.source,
            source_version=b.source_version,
            revision=b.revision,
            quality_status=b.quality_status,
            is_conflict=b.is_conflict,
        )
        for b in rows
    ]
    brief = build_research_brief(
        SecuritySnapshot(
            security_id=sec.security_id,
            code=sec.code,
            name=sec.name,
            exchange=sec.exchange,
            industry=sec.industry,
        ),
        bars,
        as_of=as_of,
        positions=_position_snapshots(db, security_id, account_id),
    )
    return DeterministicEvidenceProvider().analyze(brief)


def _dump(model: Any) -> dict[str, Any]:
    return model.model_dump(mode="json")


def dispatch_tool(name: str, arguments: dict[str, Any] | None, db: Session) -> Any:
    """Execute a whitelisted read-only tool; log every allow/deny decision."""
    try:
        validate_tool_call(name, arguments)
    except MCPWhitelistError as exc:
        logger.warning("mcp_tool_denied name=%s reason=%s", name, exc)
        raise
    args = arguments or {}
    result: Any
    logger.info("mcp_tool_call name=%s as_of=%s status=start", name, args.get("as_of"))
    try:
        if name == "get_market_overview":
            result = _dump(research.market_overview(db))
        elif name == "search_securities":
            result = _dump(
                research.list_securities(
                    q=args.get("q"),
                    industry=args.get("industry"),
                    market=args.get("market"),
                    status=None,
                    limit=args.get("limit", 50),
                    offset=args.get("offset", 0),
                    db=db,
                )
            )
        elif name == "get_security_bars":
            result = _dump(
                research.security_bars(
                    security_id=int(args["security_id"]),
                    start=None,
                    end=None,
                    as_of=parse_as_of(args.get("as_of")),
                    adjust_type=args.get("adjust_type", "none"),
                    limit=args.get("limit", 100),
                    db=db,
                )
            )
        elif name == "get_portfolio_positions":
            result = _dump(ledger.derived_positions(account_id=args.get("account_id"), db=db))
        elif name == "build_evidence_brief":
            result = _dump(
                build_evidence_snapshot(
                    db,
                    security_id=int(args["security_id"]),
                    as_of=parse_as_of(args.get("as_of")),
                    account_id=args.get("account_id"),
                )
            )
        elif name == "get_alert_events":
            result = _dump(
                alerts.list_events(
                    is_read=args.get("is_read"),
                    rule_id=args.get("rule_id"),
                    security_id=args.get("security_id"),
                    limit=args.get("limit", 50),
                    offset=args.get("offset", 0),
                    db=db,
                )
            )
        elif name == "get_backtest_runs":
            result = [
                _dump(item)
                for item in backtest.list_backtest_runs(
                    security_id=args.get("security_id"),
                    strategy_name=args.get("strategy_name"),
                    limit=args.get("limit", 20),
                    offset=args.get("offset", 0),
                    db=db,
                )
            ]
        else:  # pragma: no cover - guarded by validate_tool_call
            raise MCPWhitelistError(f"tool '{name}' is not in the read-only whitelist")
    except Exception as exc:
        logger.warning("mcp_tool_call name=%s status=error error=%s", name, exc)
        raise
    logger.info("mcp_tool_call name=%s status=ok", name)
    return result


def handle_jsonrpc(payload: dict[str, Any], db: Session) -> dict[str, Any]:
    """Minimal JSON-RPC 2.0 read-only adapter: tools/list and tools/call only."""
    request_id = payload.get("id")
    base = {"jsonrpc": "2.0", "id": request_id}
    if payload.get("jsonrpc") != "2.0":
        return {**base, "error": {"code": -32600, "message": "invalid JSON-RPC request"}}
    method = payload.get("method")
    if method == "tools/list":
        return {
            **base,
            "result": {
                "tools": [d.model_dump() for d in READ_ONLY_TOOLS.values()],
                "read_only": True,
                "safety_boundary": SAFETY_BOUNDARY,
                "allowed_tool_names": sorted(ALLOWED_TOOL_NAMES),
            },
        }
    if method == "tools/call":
        params = payload.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(name, str):
            return {**base, "error": {"code": -32602, "message": "invalid tool name"}}
        try:
            result = dispatch_tool(name, args, db)
        except MCPWhitelistError as exc:
            return {**base, "error": {"code": -32601, "message": str(exc)}}
        except HTTPException as exc:
            return {**base, "error": {"code": -32000, "message": str(exc.detail)}}
        return {**base, "result": {"content": [{"type": "json", "json": result}], "isError": False}}
    return {**base, "error": {"code": -32601, "message": f"method not allowed: {method}"}}
