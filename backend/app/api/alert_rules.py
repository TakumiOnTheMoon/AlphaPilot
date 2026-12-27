"""F24: zero-side-effect sentinel alert rules dry-run API + optional auto-sync hook."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import MarketBar, WatchlistItem
from app.domain.alert_rules_engine import (
    AlertRuleConfig,
    AlertTrigger,
    evaluate_alert_rules,
    format_alert_digest,
)
from app.domain.regime_detector import detect_market_regimes
from app.services.batch_guards import enforce_batch_limit
from app.services.quote_abstractions import get_alert_cooldown_store

logger = get_logger(__name__)
router = APIRouter(tags=["alerts"])
SENTINEL_COOLDOWN_SECONDS = 30 * 60
SENTINEL_NOTICE = (
    "哨兵规则评估为只读 Dry-Run：不写库、不发通知；自动分发仅在 "
    "AUTO_SYNC_ENABLED=true 且 ALERT_RULES_AUTO_DISPATCH_ENABLED=true 时生效。"
)


class SentinelEvalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int] | None = Field(default=None, max_length=30)
    tag: str | None = Field(default=None, max_length=64)
    drift_threshold: float | None = Field(default=None, gt=0, le=1)
    confluence_min: int | None = Field(default=None, ge=1, le=5)
    drawdown_threshold: float | None = Field(default=None, gt=0, le=1)
    volatility_threshold: float | None = Field(default=None, gt=0, le=2)
    current_positions: list[dict[str, Any]] | None = None
    cash_balance: float = Field(default=0.0, ge=0)
    target_weights: dict[str, float] | None = None
    prev_regime: str | None = None
    current_regime: str | None = None
    confluence_count: int | None = Field(default=None, ge=0, le=5)
    prev_confluence_count: int | None = Field(default=None, ge=0, le=5)
    drawdown: float | None = Field(default=None, ge=0, le=2)
    volatility: float | None = Field(default=None, ge=0, le=3)


def _selected_ids(db: Session, symbols: list[int] | None, tag: str | None) -> list[int]:
    if symbols:
        return enforce_batch_limit(
            list(dict.fromkeys(symbols)), name="symbols", min_items=0, max_items=30
        )
    rows = db.execute(select(WatchlistItem)).scalars().all()
    norm = tag.strip().lstrip("#").lower() if tag else None
    ids = [
        int(r.security_id)
        for r in rows
        if norm is None or norm in [str(t).lower() for t in (r.tags_json or [])]
    ]
    return enforce_batch_limit(list(dict.fromkeys(ids)), name="symbols", min_items=0, max_items=30)


def _latest_prices(db: Session, ids: list[int]) -> dict[str, float]:
    if not ids:
        return {}
    rows = db.execute(
        select(MarketBar.security_id, MarketBar.close)
        .where(MarketBar.security_id.in_(ids))
        .order_by(MarketBar.trade_date.desc())
    ).all()
    out: dict[str, float] = {}
    for sid, close in rows:
        key = str(sid)
        if key not in out:
            out[key] = float(close)
    return out


def build_sentinel_context(
    db: Session,
    payload: SentinelEvalRequest | None = None,
) -> tuple[AlertRuleConfig, dict[str, Any], list[int]]:
    """Assemble deterministic evaluation inputs from DB + explicit overrides (read-only)."""
    req = payload or SentinelEvalRequest()
    ids = _selected_ids(db, req.symbols, req.tag)
    cfg = AlertRuleConfig(
        drift_threshold=req.drift_threshold if req.drift_threshold is not None else 0.05,
        confluence_min=req.confluence_min if req.confluence_min is not None else 4,
        drawdown_threshold=req.drawdown_threshold if req.drawdown_threshold is not None else 0.15,
        volatility_threshold=req.volatility_threshold,
    )
    prices = _latest_prices(db, ids)
    ctx: dict[str, Any] = {
        "current_positions": req.current_positions,
        "cash_balance": req.cash_balance,
        "target_weights": req.target_weights,
        "prices": prices,
        "prev_regime": req.prev_regime,
        "current_regime": req.current_regime,
        "confluence_count": req.confluence_count,
        "prev_confluence_count": req.prev_confluence_count,
        "drawdown": req.drawdown,
        "volatility": req.volatility,
    }
    if req.current_regime is None and len(ids) >= 2:
        try:
            from app.api.portfolio_studio import load_aligned_data

            dates, close_matrix, syms = load_aligned_data(db, ids)
            if len(dates) >= 40:
                returns = [
                    [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
                    for row in close_matrix
                ]
                eq = [100000.0] * len(dates)
                for t in range(1, len(dates)):
                    eq[t] = eq[t - 1] * (1.0 + sum(r[t] for r in returns) / len(syms))
                det = detect_market_regimes(
                    dates, eq, trend_window=min(60, len(dates) // 2), vol_window=20
                )
                if det["has_regime"] and det["segments"]:
                    ctx["current_regime"] = det["current_regime"]
                    if len(det["segments"]) >= 2:
                        ctx["prev_regime"] = det["segments"][-2]["regime"]
        except Exception as exc:  # noqa: BLE001 - dry-run degrades gracefully
            logger.debug("sentinel regime context unavailable: %s", type(exc).__name__)
    if req.confluence_count is None and ids:
        try:
            from app.api.research import build_watchlist_digest_preview_data

            preview = build_watchlist_digest_preview_data(db, symbols=ids)
            ctx["confluence_count"] = max(
                (int(r.get("long_count", 0)) for r in preview.get("resonance", [])),
                default=0,
            )
        except Exception as exc:  # noqa: BLE001 - dry-run degrades gracefully
            logger.debug("sentinel confluence context unavailable: %s", type(exc).__name__)
    return cfg, ctx, ids


def evaluate_sentinel(
    db: Session,
    payload: SentinelEvalRequest | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Pure read-only evaluation returning triggers, summary and cooldown status."""
    cfg, ctx, ids = build_sentinel_context(db, payload)
    triggers = evaluate_alert_rules(cfg, **ctx)
    current = now or datetime.now(UTC)
    store = get_alert_cooldown_store()
    cooldown_status = [
        {
            "cooldown_key": t.cooldown_key,
            "cooling_down": store.is_cooling_down(
                t.cooldown_key, current, SENTINEL_COOLDOWN_SECONDS
            ),
        }
        for t in triggers
    ]
    return {
        "as_of": current.isoformat(),
        "evaluated_count": len(ids),
        "triggers": [t.as_dict() for t in triggers],
        "markdown_summary": format_alert_digest(triggers, as_of=current.date().isoformat()),
        "cooldown_status": cooldown_status,
        "notice": SENTINEL_NOTICE,
    }


@router.post("/alerts/sentinel/evaluate")
def sentinel_evaluate(
    payload: SentinelEvalRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Zero-side-effect sentinel dry-run (no DB writes, no notifications)."""
    return evaluate_sentinel(db, payload)


def run_post_sync_sentinel_hook(
    session: Session,
    *,
    now: datetime | None = None,
    payload: SentinelEvalRequest | None = None,
) -> dict[str, Any]:
    """Optional post-sync alert evaluation + cooldown-deduped push (never raises)."""
    settings = get_settings()
    if not (settings.auto_sync_enabled and settings.alert_rules_auto_dispatch_enabled):
        return {"status": "disabled"}
    current = now or datetime.now(UTC)
    try:
        result = evaluate_sentinel(session, payload, now=current)
        triggers = [AlertTrigger(**t) for t in result["triggers"]]
        store = get_alert_cooldown_store()
        fresh = [
            t
            for t in triggers
            if not store.is_cooling_down(t.cooldown_key, current, SENTINEL_COOLDOWN_SECONDS)
        ]
        for t in fresh:
            store.mark(t.cooldown_key, current)
        if not fresh:
            return {
                "status": "skipped",
                "reason": "no_new_triggers",
                "evaluated_count": result["evaluated_count"],
            }
        from app.services.notifications.channels import NotificationMessage, dispatch_notification

        results = dispatch_notification(
            NotificationMessage(
                title="AlphaPilot 哨兵预警",
                markdown_body=format_alert_digest(fresh, as_of=current.date().isoformat()),
                severity="warning",
                tags=["哨兵"],
            )
        )
        return {
            "status": "sent" if any(r.ok for r in results) else "failed",
            "trigger_count": len(fresh),
            "channels": [r.channel for r in results if r.ok],
        }
    except Exception as exc:  # noqa: BLE001 - hook must never block auto-sync
        logger.warning("post-sync sentinel hook failed (swallowed): %s", type(exc).__name__)
        return {"status": "failed", "error": type(exc).__name__}
