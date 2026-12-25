"""Phase Y Stage 4: data-quality deep audit API (auth required)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.db.models import MarketBar, SecurityMaster, SymbolAnalyticsSnapshot, SystemRuntimeEvent
from app.domain.data_quality import (
    AUDIT_NOTE,
    QualityBar,
    audit_quality,
)

router = APIRouter(tags=["research"])

AUDIT_EVENT_TYPE = "data_quality_audit"


class DataQualityAuditRequest(BaseModel):
    security_ids: list[int] | None = None
    limit: int = Field(default=20, ge=1, le=200)
    gap_threshold_days: int = Field(default=5, ge=1, le=60)
    jump_threshold_pct: float = Field(default=11.0, ge=1.0, le=100.0)
    persist: bool = True


class DataQualityIssueOut(BaseModel):
    code: str
    severity: str
    trade_date: str
    message: str
    fix_code: str
    detail: dict[str, Any] = Field(default_factory=dict)


class DataQualityReportOut(BaseModel):
    symbol: str
    security_id: int | None = None
    code: str | None = None
    name: str | None = None
    bar_count: int = 0
    issue_count: int = 0
    issues: list[DataQualityIssueOut] = Field(default_factory=list)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_code: dict[str, int] = Field(default_factory=dict)


class DataQualityAuditResponse(BaseModel):
    audited_symbols: int = 0
    total_issues: int = 0
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_code: dict[str, int] = Field(default_factory=dict)
    summary_counts: dict[str, int] = Field(default_factory=dict)
    reports: list[DataQualityReportOut] = Field(default_factory=list)
    generated_at: str | None = None
    notice: str = AUDIT_NOTE


def _trusted_bars(db: Session, security_id: int) -> list[MarketBar]:
    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
        .order_by(MarketBar.trade_date)
    )
    return list(db.execute(stmt).scalars().all())


def _latest_snapshot_date(db: Session, security_id: int) -> str | None:
    row = db.execute(
        select(SymbolAnalyticsSnapshot.as_of_date)
        .where(SymbolAnalyticsSnapshot.symbol == str(security_id))
        .order_by(SymbolAnalyticsSnapshot.as_of_date.desc())
        .limit(1)
    ).scalar_one_or_none()
    return row.isoformat() if row else None


@router.post("/research/data-quality/audit", response_model=DataQualityAuditResponse)
def research_data_quality_audit(
    payload: DataQualityAuditRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DataQualityAuditResponse:
    """Run data-quality checks on requested symbols (or sample the exchange) and persist summary."""
    if payload.security_ids:
        sec_ids = list(dict.fromkeys(payload.security_ids))[: payload.limit]
    else:
        sec_ids = list(
            db.execute(
                select(SecurityMaster.security_id)
                .order_by(SecurityMaster.security_id)
                .limit(payload.limit)
            ).scalars()
        )
    reports: list[DataQualityReportOut] = []
    for sid in sec_ids:
        sec = db.get(SecurityMaster, sid)
        if sec is None:
            continue
        bars = _trusted_bars(db, sid)
        quality_bars = [
            QualityBar(
                trade_date=b.trade_date.isoformat(),
                open=float(b.open),
                high=float(b.high),
                low=float(b.low),
                close=float(b.close),
                volume=float(b.volume or 0),
            )
            for b in bars
        ]
        latest_snap = _latest_snapshot_date(db, sid)
        report = audit_quality(
            str(sid),
            quality_bars,
            latest_snapshot_date=latest_snap,
            gap_threshold_days=payload.gap_threshold_days,
            jump_threshold_pct=payload.jump_threshold_pct,
        )
        reports.append(
            DataQualityReportOut(
                symbol=report.symbol,
                security_id=sec.security_id,
                code=sec.code,
                name=sec.name,
                bar_count=report.bar_count,
                issue_count=report.issue_count,
                issues=[DataQualityIssueOut(**i.__dict__) for i in report.issues],
                by_severity=report.by_severity,
                by_code=report.by_code,
            )
        )
    total_issues = sum(r.issue_count for r in reports)
    by_severity: dict[str, int] = {}
    by_code: dict[str, int] = {}
    for r in reports:
        for k, v in r.by_severity.items():
            by_severity[k] = by_severity.get(k, 0) + v
        for k, v in r.by_code.items():
            by_code[k] = by_code.get(k, 0) + v
    now = datetime.now(UTC).isoformat()
    response = DataQualityAuditResponse(
        audited_symbols=len(reports),
        total_issues=total_issues,
        by_severity=by_severity,
        by_code=by_code,
        summary_counts={
            level: by_severity.get(level, 0)
            for level in ("info", "warning", "critical")
            if by_severity.get(level, 0) > 0
        },
        reports=reports,
        generated_at=now,
        notice=AUDIT_NOTE,
    )
    if payload.persist:
        try:
            db.add(
                SystemRuntimeEvent(
                    event_type=AUDIT_EVENT_TYPE,
                    severity="warning" if total_issues > 0 else "info",
                    source="data_quality",
                    message=f"数据质量巡检：{len(reports)} 标的 / {total_issues} 问题",
                    payload={
                        "generated_at": now,
                        "summary": response.model_dump(),
                    },
                )
            )
            db.commit()
        except Exception:  # noqa: BLE001 - audit logging must not fail the request
            db.rollback()
    return response


@router.get("/research/data-quality/audit/latest", response_model=DataQualityAuditResponse)
def research_data_quality_latest(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DataQualityAuditResponse:
    """Return the most recent persisted data-quality audit report."""
    event = (
        db.execute(
            select(SystemRuntimeEvent)
            .where(SystemRuntimeEvent.event_type == AUDIT_EVENT_TYPE)
            .order_by(SystemRuntimeEvent.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if event is None:
        return DataQualityAuditResponse(audited_symbols=0, total_issues=0, notice=AUDIT_NOTE)
    summary = dict((event.payload or {}).get("summary") or {})
    severity = summary.get("by_severity") or {}
    summary["summary_counts"] = {
        level: int(severity.get(level, 0))
        for level in ("info", "warning", "critical")
        if int(severity.get(level, 0)) > 0
    }
    return (
        DataQualityAuditResponse(**summary)
        if summary
        else DataQualityAuditResponse(audited_symbols=0, total_issues=0, notice=AUDIT_NOTE)
    )


@router.get("/research/data-quality/audit/latest/export.csv")
def research_data_quality_latest_export_csv(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the latest persisted quality-audit issue details (BOM + formula-safe)."""
    from app.domain.export import render_csv

    event = (
        db.execute(
            select(SystemRuntimeEvent)
            .where(SystemRuntimeEvent.event_type == AUDIT_EVENT_TYPE)
            .order_by(SystemRuntimeEvent.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if event is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "no_audit_report", "message": "暂无数据质量巡检报告"}},
        )
    summary = (event.payload or {}).get("summary") or {}
    headers = [
        "symbol",
        "code",
        "name",
        "trade_date",
        "issue_code",
        "severity",
        "fix_code",
        "message",
        "detail",
    ]
    rows = []
    for report in summary.get("reports", []):
        for issue in report.get("issues", []):
            rows.append(
                [
                    report.get("symbol", ""),
                    report.get("code", ""),
                    report.get("name", ""),
                    issue.get("trade_date", ""),
                    issue.get("code", ""),
                    issue.get("severity", ""),
                    issue.get("fix_code", ""),
                    issue.get("message", ""),
                    str(issue.get("detail", {})),
                ]
            )
    content = "\ufeff" + render_csv(headers, rows)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="data_quality_audit.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
