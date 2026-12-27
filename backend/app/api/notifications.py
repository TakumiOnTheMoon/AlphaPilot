"""F23: multi-channel notification status, test and dispatch APIs (secret-free)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.services.notifications.channels import (
    CHANNEL_NAMES,
    MAX_BODY_CHARS,
    NotificationMessage,
    channel_status,
    dispatch_notification,
)

router = APIRouter(tags=["notifications"])

NOTIFICATIONS_NOTE = (
    "多渠道推送均为研究辅助消息；所有 Webhook/Token/Secret 仅存本地环境，状态接口仅返回脱敏布尔值。"
)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


class NotificationTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channels: list[str] | None = None


class NotificationDispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(default="custom", pattern="^(digest|rebalance|custom)$")
    channels: list[str] | None = None
    title: str | None = Field(default=None, max_length=120)
    markdown_body: str | None = Field(default=None, max_length=MAX_BODY_CHARS)
    symbols: list[int] | None = None
    tag: str | None = None
    positions: list[dict[str, Any]] | None = None
    cash_balance: float = Field(default=0.0, ge=0)
    allocation_method: str = "equal_weight"


@router.get("/notifications/channels")
def notification_channels(
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Secret-free status of all 7 push channels."""
    return {"channels": channel_status(), "notice": NOTIFICATIONS_NOTE}


@router.post("/notifications/test")
def notification_test(
    payload: NotificationTestRequest | None = None,
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Send a harmless test notification to selected enabled+configured channels."""
    selected = payload.channels if payload and payload.channels else list(CHANNEL_NAMES)
    unknown = [c for c in selected if c not in CHANNEL_NAMES]
    if unknown:
        raise _error(422, "unknown_channel", f"未知推送渠道: {', '.join(unknown)}")
    available = [
        item["channel"]
        for item in channel_status()
        if item["channel"] in selected and item["enabled"] and item["configured"]
    ]
    if not available:
        raise _error(400, "no_configured_channels", "没有已启用且配置完成的推送渠道")
    results = dispatch_notification(
        NotificationMessage(
            title="AlphaPilot 推送通道测试",
            markdown_body="研究辅助测试消息：通道配置有效，不构成投资建议。",
            severity="info",
            tags=["测试"],
        ),
        channels=available,
    )
    return {"results": [asdict(r) for r in results], "notice": NOTIFICATIONS_NOTE}


@router.post("/notifications/dispatch")
def notification_dispatch(
    payload: NotificationDispatchRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Broadcast a digest, rebalance plan or custom research summary (read-only)."""
    selected = payload.channels if payload.channels else list(CHANNEL_NAMES)
    unknown = [c for c in selected if c not in CHANNEL_NAMES]
    if unknown:
        raise _error(422, "unknown_channel", f"未知推送渠道: {', '.join(unknown)}")
    if payload.markdown_body and len(payload.markdown_body) > MAX_BODY_CHARS:
        raise _error(422, "body_too_long", f"消息正文不能超过 {MAX_BODY_CHARS} 字符")

    title = payload.title or "AlphaPilot 研究摘要"
    body = payload.markdown_body or ""
    if payload.kind == "digest":
        from app.api.research import build_watchlist_digest_preview_data

        preview = build_watchlist_digest_preview_data(db, symbols=payload.symbols, tag=payload.tag)
        title = payload.title or "AlphaPilot 自选股每日巡检摘要"
        body = preview["markdown_summary"][:MAX_BODY_CHARS]
    elif payload.kind == "rebalance":
        from app.api.portfolio_studio import RebalancePlanRequest, RebalancePositionIn, _build_plan

        symbols = payload.symbols or []
        if len(symbols) < 2:
            raise _error(422, "validation_error", "调仓计划推送需要至少 2 只标的 symbols")
        plan = _build_plan(
            db,
            RebalancePlanRequest(
                symbols=symbols,
                positions=[
                    RebalancePositionIn(
                        symbol=str(p.get("symbol", "")), shares=float(p.get("shares", 0))
                    )
                    for p in (payload.positions or [])
                ],
                cash_balance=payload.cash_balance,
                allocation_method=payload.allocation_method,
            ),
        )
        title = payload.title or "AlphaPilot 组合调仓计划摘要"
        lines = [
            f"- {o['symbol']} {o['side']} {o['trade_shares']} 股（偏离 {(o['drift_pct'] * 100):.2f}%）"
            for o in plan["orders"]
            if o["side"] != "HOLD"
        ]
        lines.append(
            f"- 预计费用 {plan['summary']['total_estimated_cost']:.2f} · 预计剩余现金 {plan['summary']['projected_cash']:.2f}"
        )
        body = "\n".join(lines)[:MAX_BODY_CHARS]
    elif not body:
        raise _error(422, "validation_error", "自定义推送需要 markdown_body")

    message = NotificationMessage(
        title=title[:120], markdown_body=body[:MAX_BODY_CHARS], severity="info", tags=["研究"]
    )
    results = dispatch_notification(message, channels=selected)
    return {
        "results": [asdict(r) for r in results],
        "message": {"title": message.title, "preview": message.markdown_body[:500]},
        "notice": NOTIFICATIONS_NOTE,
    }
