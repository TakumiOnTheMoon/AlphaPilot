"""Read-only MCP tool registry with strict whitelist validation (Phase D / ADR-0008).

Zero external MCP SDK dependency: lightweight JSON-RPC 2.0 dispatcher over the existing
read-only query functions. Only whitelisted read-only tools are exposed; every tool has
`read_only=True` and `side_effects="none"`. No write, shell, file or broker tools exist.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

SAFETY_BOUNDARY = (
    "只读白名单：仅开放查询与证据汇总；严禁写库、券商交易、Shell 执行、文件读写与凭据访问。"
)
FORBIDDEN_CAPABILITIES = (
    "write_database",
    "broker_trading",
    "shell_exec",
    "file_read_write",
    "credential_access",
)


class MCPWhitelistError(ValueError):
    """Raised when a tool call is outside the read-only whitelist or has invalid args."""


class MCPToolDefinition(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: Literal[True] = True
    side_effects: Literal["none"] = "none"


READ_ONLY_TOOLS: dict[str, MCPToolDefinition] = {
    "get_market_overview": MCPToolDefinition(
        name="get_market_overview",
        description="读取市场总览（Mock 数据、覆盖数量、指数与数据质量告警）。",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "search_securities": MCPToolDefinition(
        name="search_securities",
        description="按代码/名称、行业、市场筛选证券列表（只读）。",
        input_schema={
            "type": "object",
            "properties": {
                "q": {"type": "string", "maxLength": 64},
                "industry": {"type": "string", "maxLength": 64},
                "market": {"type": "string", "maxLength": 16},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
    ),
    "get_security_bars": MCPToolDefinition(
        name="get_security_bars",
        description="读取标的日线；支持 as_of 时间点过滤（ADR-0004 防未来函数）。",
        input_schema={
            "type": "object",
            "properties": {
                "security_id": {"type": "integer", "minimum": 1},
                "as_of": {"type": "string", "format": "date-time"},
                "adjust_type": {
                    "type": "string",
                    "enum": ["none", "qfq", "hfq"],
                    "default": "none",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
            },
            "required": ["security_id"],
            "additionalProperties": False,
        },
    ),
    "get_portfolio_positions": MCPToolDefinition(
        name="get_portfolio_positions",
        description="由账本流水实时派生当前持仓（Mock 估值，不落库、不修改流水）。",
        input_schema={
            "type": "object",
            "properties": {"account_id": {"type": "integer", "minimum": 1}},
            "additionalProperties": False,
        },
    ),
    "build_evidence_brief": MCPToolDefinition(
        name="build_evidence_brief",
        description="生成带完整 EvidenceRef 的结构化研究简报（只读，不持久化）。",
        input_schema={
            "type": "object",
            "properties": {
                "security_id": {"type": "integer", "minimum": 1},
                "as_of": {"type": "string", "format": "date-time"},
                "account_id": {"type": "integer", "minimum": 1},
            },
            "required": ["security_id"],
            "additionalProperties": False,
        },
    ),
    "get_alert_events": MCPToolDefinition(
        name="get_alert_events",
        description="查询站内提醒事件与证据快照（只读；不提供规则创建/修改/删除工具）。",
        input_schema={
            "type": "object",
            "properties": {
                "is_read": {"type": "boolean"},
                "rule_id": {"type": "integer", "minimum": 1},
                "security_id": {"type": "integer", "minimum": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
    ),
    "get_backtest_runs": MCPToolDefinition(
        name="get_backtest_runs",
        description="查询历史模拟回测记录（只读；不提供触发回测写入或交易工具）。",
        input_schema={
            "type": "object",
            "properties": {
                "security_id": {"type": "integer", "minimum": 1},
                "strategy_name": {"type": "string", "enum": ["MA_CROSS", "MOMENTUM"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
        },
    ),
}

ALLOWED_TOOL_NAMES: frozenset[str] = frozenset(READ_ONLY_TOOLS)


def validate_tool_call(name: str, arguments: dict[str, Any] | None = None) -> MCPToolDefinition:
    """Enforce whitelist and argument schema (clamp pagination to safe bounds)."""
    if name not in ALLOWED_TOOL_NAMES:
        raise MCPWhitelistError(f"tool '{name}' is not in the read-only whitelist")
    definition = READ_ONLY_TOOLS[name]
    args = arguments or {}
    if not isinstance(args, dict):
        raise MCPWhitelistError("arguments must be a JSON object")
    properties = definition.input_schema.get("properties", {})
    unknown = set(args) - set(properties)
    if unknown:
        raise MCPWhitelistError(f"unsupported arguments: {', '.join(sorted(unknown))}")
    for req in definition.input_schema.get("required", []):
        if req not in args:
            raise MCPWhitelistError(f"missing required argument: {req}")
    for key in ("limit", "offset"):
        if key in args:
            value = args[key]
            if not isinstance(value, int) or isinstance(value, bool):
                raise MCPWhitelistError(f"{key} must be an integer")
            maximum = properties[key].get("maximum", 200)
            minimum = properties[key].get("minimum", 0)
            args[key] = max(minimum, min(maximum, value))
    return definition
