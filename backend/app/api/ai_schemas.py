"""Pydantic v2 schemas for Phase D AI evidence chain and MCP tools."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.evidence import BriefStatement, EvidenceRef, ResearchBrief
from app.mcp.registry import MCPToolDefinition


class BriefRequest(BaseModel):
    security_id: int = Field(ge=1)
    as_of: datetime | None = None
    account_id: int | None = Field(default=None, ge=1)
    persist: bool = True


class BriefResponse(BaseModel):
    note_id: int | None = None
    brief: ResearchBrief


class ResearchNoteOut(BaseModel):
    id: int
    security_id: int
    code: str
    name: str
    query_params: dict[str, Any]
    as_of: datetime | None = None
    provider: str
    model: str
    prompt_version: str
    input_snapshot: str
    data_snapshot: str
    summary: str
    evidence_refs: list[EvidenceRef]
    statements: list[BriefStatement] = Field(default_factory=list)
    status: str
    captured_at: datetime


class MCPToolsResponse(BaseModel):
    read_only: bool = True
    no_trading: bool = True
    no_shell: bool = True
    safety_boundary: str
    forbidden_capabilities: list[str]
    tools: list[MCPToolDefinition]


class MCPJsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Any = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)
