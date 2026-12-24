"""Phase D REST API: evidence briefs, research notes audit and read-only MCP discovery."""

from __future__ import annotations

from datetime import UTC
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.ai_schemas import (
    BriefRequest,
    BriefResponse,
    MCPJsonRpcRequest,
    MCPToolsResponse,
    ResearchNoteOut,
)
from app.api.deps import CurrentUser, get_db, require_auth
from app.db.models import AiResearchNote, SecurityMaster
from app.domain.evidence import BriefStatement, EvidenceRef
from app.mcp.registry import FORBIDDEN_CAPABILITIES, READ_ONLY_TOOLS, SAFETY_BOUNDARY
from app.mcp.tools import build_evidence_snapshot, handle_jsonrpc

router = APIRouter(tags=["ai", "mcp"])


@router.post("/ai/brief", response_model=BriefResponse)
def create_brief(
    payload: BriefRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BriefResponse:
    """Generate a deterministic, evidence-bound brief; optionally persist as audit note."""
    as_of = payload.as_of
    if as_of is not None and as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=UTC)
    brief = build_evidence_snapshot(
        db,
        security_id=payload.security_id,
        as_of=as_of,
        account_id=payload.account_id,
    )
    note_id: int | None = None
    if payload.persist:
        note = AiResearchNote(
            security_id=payload.security_id,
            query_params={
                "security_id": payload.security_id,
                "as_of": as_of.isoformat() if as_of else None,
                "account_id": payload.account_id,
            },
            as_of=as_of,
            provider=brief.provider,
            model=brief.model,
            prompt_version=brief.prompt_version,
            input_snapshot=brief.input_snapshot,
            data_snapshot=brief.data_snapshot,
            summary=brief.summary,
            evidence_refs=[r.model_dump(mode="json") for r in brief.evidence_refs],
            output=brief.model_dump(mode="json"),
            status="success",
        )
        db.add(note)
        db.commit()
        db.refresh(note)
        note_id = note.id
    return BriefResponse(note_id=note_id, brief=brief)


@router.get("/ai/notes", response_model=list[ResearchNoteOut])
def list_notes(
    security_id: int | None = Query(default=None, ge=1),
    symbol: str | None = Query(default=None, description="Phase P: filter by stock code or name"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[ResearchNoteOut]:
    stmt = select(AiResearchNote, SecurityMaster).join(
        SecurityMaster, AiResearchNote.security_id == SecurityMaster.security_id
    )
    if security_id is not None:
        stmt = stmt.where(AiResearchNote.security_id == security_id)
    if symbol:
        like = f"%{symbol.strip()}%"
        stmt = stmt.where(SecurityMaster.code.ilike(like) | SecurityMaster.name.ilike(like))
    rows = db.execute(stmt.order_by(AiResearchNote.id.desc()).limit(limit).offset(offset)).all()
    out: list[ResearchNoteOut] = []
    for note, sec in rows:
        output = note.output or {}
        statements = output.get("statements", [])
        out.append(
            ResearchNoteOut(
                id=note.id,
                security_id=sec.security_id,
                code=sec.code,
                name=sec.name,
                query_params=note.query_params or {},
                as_of=note.as_of,
                provider=note.provider,
                model=note.model,
                prompt_version=note.prompt_version,
                input_snapshot=note.input_snapshot,
                data_snapshot=note.data_snapshot,
                summary=note.summary,
                evidence_refs=[EvidenceRef.model_validate(r) for r in note.evidence_refs],
                statements=[BriefStatement.model_validate(s) for s in statements],
                status=note.status,
                captured_at=note.captured_at,
            )
        )
    return out


@router.get("/mcp/tools", response_model=MCPToolsResponse)
def mcp_tools(_auth: CurrentUser = Depends(require_auth)) -> MCPToolsResponse:
    """List the read-only MCP whitelist and safety boundary."""
    return MCPToolsResponse(
        read_only=True,
        no_trading=True,
        no_shell=True,
        safety_boundary=SAFETY_BOUNDARY,
        forbidden_capabilities=list(FORBIDDEN_CAPABILITIES),
        tools=list(READ_ONLY_TOOLS.values()),
    )


@router.post("/mcp/rpc")
def mcp_rpc(
    payload: MCPJsonRpcRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """JSON-RPC 2.0 read-only adapter (tools/list, tools/call over whitelisted tools)."""
    return handle_jsonrpc(payload.model_dump(), db)
