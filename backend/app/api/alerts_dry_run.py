"""F04: read-only alert rule dry-run preview (zero side effects, no notifications)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.db.models import AlertEvent, AlertRule, MarketBar, SecurityMaster, WatchlistItem
from app.domain.alerts import AlertBarInput, AlertRuleInput, evaluate_rules
from app.services.batch_guards import enforce_batch_limit

router = APIRouter(tags=["alerts"])

DRY_RUN_NOTICE = (
    "告警规则 Dry-Run 预览为只读模拟：复用既有判定与冷却窗口计算，"
    "强制不发送 Telegram/通知、不写入 alert_events、不更新冷却记录。"
)


class AlertDryRunRequest(BaseModel):
    symbols: list[int] | None = Field(default=None, max_length=100)
    tag: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=20, ge=1, le=50)


@router.post("/research/alerts/dry-run")
def alerts_dry_run(
    payload: AlertDryRunRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Preview which symbols/rules would fire now without sending or persisting anything."""
    now = datetime.now(UTC)
    selected_ids: list[int] | None = None
    if payload.symbols:
        selected_ids = enforce_batch_limit(payload.symbols, name="symbols", max_items=payload.limit)
    elif payload.tag:
        norm = payload.tag.strip().lstrip("#").lower()
        items = db.execute(select(WatchlistItem)).scalars().all()
        selected_ids = list(
            dict.fromkeys(
                int(item.security_id)
                for item in items
                if norm in [str(t).lower() for t in (item.tags_json or [])]
            )
        )[: payload.limit]
        if not selected_ids:
            return {
                "scanned_symbols": 0,
                "rules_scanned": 0,
                "would_trigger": 0,
                "cooling_down": 0,
                "items": [],
                "notice": DRY_RUN_NOTICE,
            }

    rules = list(db.execute(select(AlertRule).order_by(AlertRule.id)).scalars().all())
    if selected_ids is not None:
        id_set = set(selected_ids)
        rules = [r for r in rules if r.security_id is None or r.security_id in id_set]
    recent: dict[int, datetime] = {}
    for rid, max_ts in db.execute(
        select(AlertEvent.rule_id, func.max(AlertEvent.triggered_at))
        .where(AlertEvent.rule_id.is_not(None))
        .group_by(AlertEvent.rule_id)
    ):
        if rid is not None and max_ts is not None:
            recent[int(rid)] = max_ts

    bars_stmt = select(MarketBar).where(
        MarketBar.adjust_type == "none", MarketBar.disclosed_at.is_not(None)
    )
    if selected_ids is not None:
        bars_stmt = bars_stmt.where(MarketBar.security_id.in_(selected_ids))
    bars = list(db.execute(bars_stmt.order_by(MarketBar.trade_date, MarketBar.id)).scalars().all())
    bars_by_security: dict[int, list[AlertBarInput]] = defaultdict(list)
    for b in bars:
        bars_by_security[int(b.security_id)].append(
            AlertBarInput(
                id=b.id,
                security_id=int(b.security_id),
                business_time=b.business_time,
                disclosed_at=b.disclosed_at,
                captured_at=b.captured_at,
                close=b.close,
                volume=b.volume,
                source=b.source,
                source_version=b.source_version,
                revision=b.revision,
                quality_status=b.quality_status,
                is_conflict=b.is_conflict,
            )
        )

    rule_inputs = [
        AlertRuleInput(
            id=r.id,
            name=r.name,
            rule_type=r.rule_type,
            params=r.params or {},
            security_id=r.security_id,
            enabled=r.enabled,
            cooldown_minutes=r.cooldown_minutes,
            last_triggered_at=r.last_triggered_at,
        )
        for r in rules
    ]
    # Pure evaluation: on_notification=None -> no external calls, no DB writes.
    result = evaluate_rules(
        rule_inputs,
        bars_by_security,
        now=now,
        recent_triggers=recent,
        on_notification=None,
    )
    sec_map = {s.security_id: s for s in db.execute(select(SecurityMaster)).scalars().all()}
    preview_items: list[dict[str, Any]] = []
    for cand in result.triggered:
        sid = cand.security_id
        latest_close = (
            bars_by_security[int(sid)][-1].close
            if sid is not None and bars_by_security.get(int(sid))
            else None
        )
        sec = sec_map.get(int(sid)) if sid is not None else None
        preview_items.append(
            {
                "rule_id": cand.rule_id,
                "rule_name": cand.rule_name,
                "security_id": sid,
                "code": sec.code if sec else None,
                "name": sec.name if sec else None,
                "current_price": latest_close,
                "in_cooldown": False,
                "message": cand.message,
                "business_time": cand.business_time.isoformat(),
            }
        )
    # Also report rules currently in cooldown (read-only).
    cooling = 0
    for rule in rule_inputs:
        if not rule.enabled:
            continue
        last = recent.get(rule.id) or rule.last_triggered_at
        if last is not None and (now - last).total_seconds() < rule.cooldown_minutes * 60:
            cooling += 1
    scanned_symbols = len(selected_ids) if selected_ids is not None else len(bars_by_security)
    return {
        "scanned_symbols": scanned_symbols,
        "rules_scanned": result.scanned_rules,
        "would_trigger": len(preview_items),
        "cooling_down": cooling,
        "items": preview_items[: payload.limit],
        "notice": DRY_RUN_NOTICE,
    }
