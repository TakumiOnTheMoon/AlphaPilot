"""F26: periodic review report preview, Markdown export and optional dispatch APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.domain.report_builder import build_periodic_report
from app.services.notifications.channels import (
    CHANNEL_NAMES,
    NotificationMessage,
    dispatch_notification,
)

router = APIRouter(tags=["reports"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


class PeriodicReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: str = Field(default="weekly", pattern="^(weekly|monthly)$")
    symbols: list[int] | None = Field(default=None, max_length=20)
    tag: str | None = Field(default=None, max_length=64)
    dispatch_channels: list[str] = Field(default_factory=list)


def _collect_report(db: Session, payload: PeriodicReportRequest) -> dict[str, Any]:
    from app.api.portfolio_studio import (
        CorrelationRiskRequest,
        RebalancePlanRequest,
        _build_plan,
        load_aligned_data,
        portfolio_correlation_risk,
    )
    from app.api.regime import RegimeAnalyzeRequest, regime_analyze
    from app.api.research import build_watchlist_digest_preview_data
    from app.db.models import WatchlistItem
    from app.domain.portfolio_backtest import run_portfolio_rebalance_backtest
    from app.services.batch_guards import enforce_batch_limit

    ids: list[int] = []
    if payload.symbols:
        ids = enforce_batch_limit(
            list(dict.fromkeys(payload.symbols)), name="symbols", min_items=0, max_items=20
        )
    else:
        rows = db.execute(select(WatchlistItem)).scalars().all()
        norm = payload.tag.strip().lstrip("#").lower() if payload.tag else None
        ids = [
            int(r.security_id)
            for r in rows
            if norm is None or norm in [str(t).lower() for t in (r.tags_json or [])]
        ][:20]

    portfolio_summary: dict[str, Any] | None = None
    regime_summary: dict[str, Any] | None = None
    risk_contrib: dict[str, Any] | None = None
    digest_summary: dict[str, Any] | None = None
    rebalance_plan: dict[str, Any] | None = None

    if len(ids) >= 2:
        try:
            dates, close_matrix, syms = load_aligned_data(db, ids)
            res = run_portfolio_rebalance_backtest(dates, close_matrix, syms)
            portfolio_summary = {**res["metrics"], "drawdowns": res["drawdowns"]}
        except (HTTPException, ValueError):
            portfolio_summary = None
        try:
            regime_summary = regime_analyze(RegimeAnalyzeRequest(symbols=ids), db)
        except (HTTPException, ValueError):
            regime_summary = None
        try:
            risk_contrib = portfolio_correlation_risk(
                CorrelationRiskRequest(symbols=ids, allocation_method="erc", window=120), db
            )
        except (HTTPException, ValueError):
            risk_contrib = None
        try:
            rebalance_plan = _build_plan(
                db,
                RebalancePlanRequest(
                    symbols=ids,
                    cash_balance=0.0,
                    allocation_method="equal_weight",
                    include_risk_comparison=False,
                ),
            )
        except (HTTPException, ValueError):
            rebalance_plan = None
    try:
        digest_summary = build_watchlist_digest_preview_data(
            db, symbols=ids or None, tag=payload.tag
        )
    except (HTTPException, ValueError):
        digest_summary = None

    report = build_periodic_report(
        payload.period,
        portfolio_summary=portfolio_summary,
        regime_summary=regime_summary,
        risk_contrib=risk_contrib,
        digest_summary=digest_summary,
        rebalance_plan=rebalance_plan,
    )
    return {
        **report,
        "symbols": ids,
        "components": {
            "portfolio_summary": portfolio_summary,
            "regime_summary": regime_summary,
            "risk_contrib": risk_contrib,
            "digest_summary": digest_summary is not None,
            "rebalance_plan": rebalance_plan is not None,
        },
    }


def _maybe_dispatch(
    payload: PeriodicReportRequest, markdown_report: str, title: str
) -> list[dict[str, Any]]:
    if not payload.dispatch_channels:
        return []
    unknown = [c for c in payload.dispatch_channels if c not in CHANNEL_NAMES]
    if unknown:
        raise _error(422, "unknown_channel", f"未知推送渠道: {', '.join(unknown)}")
    results = dispatch_notification(
        NotificationMessage(
            title=title[:120],
            markdown_body=markdown_report[:3500],
            severity="info",
            tags=["复盘"],
        ),
        channels=payload.dispatch_channels,
    )
    return [
        {
            "channel": r.channel,
            "ok": r.ok,
            "status_code": r.status_code,
            "error_code": r.error_code,
            "duration_ms": r.duration_ms,
        }
        for r in results
    ]


@router.post("/reports/periodic/preview")
def periodic_report_preview(
    payload: PeriodicReportRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Structured JSON + Markdown periodic review preview (read-only unless dispatch_channels given)."""
    req = payload or PeriodicReportRequest()
    report = _collect_report(db, req)
    report["dispatch_results"] = _maybe_dispatch(req, report["markdown_report"], report["title"])
    return report


@router.post("/reports/periodic/export.md")
def periodic_report_export_md(
    payload: PeriodicReportRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Download periodic review Markdown report (UTF-8 attachment)."""
    req = payload or PeriodicReportRequest()
    report = _collect_report(db, req)
    _maybe_dispatch(req, report["markdown_report"], report["title"])
    return Response(
        content=report["markdown_report"],
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="alpha_pilot_{req.period}_review.md"'
        },
    )
