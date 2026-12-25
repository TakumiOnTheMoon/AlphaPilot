"""F01: optional post-sync lightweight data-quality audit hook.

Called from the auto-sync pipeline only when ``AUTO_SYNC_ENABLED=true`` and
``AUTO_SYNC_QUALITY_AUDIT_ENABLED=true``. Samples trusted daily bars, runs deterministic
quality checks, and writes a compact summary to ``system_runtime_events``. Any failure is
logged and swallowed so the sync pipeline is never interrupted.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import MarketBar, SecurityMaster
from app.domain.data_quality import QualityBar, audit_quality
from app.services.diagnostics import record_runtime_event

logger = get_logger(__name__)

DEFAULT_AUDIT_SAMPLE_LIMIT = 20


def run_post_sync_quality_audit(
    session: Session, *, limit: int = DEFAULT_AUDIT_SAMPLE_LIMIT
) -> dict[str, Any]:
    """Run a lightweight audit on a sample of securities; never raises."""
    try:
        sec_ids = list(
            session.execute(
                select(SecurityMaster.security_id)
                .order_by(SecurityMaster.security_id)
                .limit(max(1, min(100, int(limit))))
            ).scalars()
        )
        total_issues = 0
        by_severity: dict[str, int] = {}
        by_code: dict[str, int] = {}
        audited = 0
        for sid in sec_ids:
            bars = list(
                session.execute(
                    select(MarketBar)
                    .where(
                        MarketBar.security_id == sid,
                        MarketBar.adjust_type == "none",
                        MarketBar.is_conflict.is_(False),
                        MarketBar.disclosed_at.is_not(None),
                    )
                    .order_by(MarketBar.trade_date)
                ).scalars()
            )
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
            report = audit_quality(str(sid), quality_bars)
            audited += 1
            total_issues += report.issue_count
            for k, v in report.by_severity.items():
                by_severity[k] = by_severity.get(k, 0) + v
            for k, v in report.by_code.items():
                by_code[k] = by_code.get(k, 0) + v
        summary = {
            "audited_symbols": audited,
            "total_issues": total_issues,
            "by_severity": by_severity,
            "by_code": by_code,
        }
        record_runtime_event(
            "data_quality_audit",
            message=f"同步后置质量巡检：{audited} 标的 / {total_issues} 问题",
            severity="warning" if total_issues > 0 else "info",
            source="auto_sync_quality_hook",
            payload={"summary": summary},
        )
        return summary
    except Exception as exc:  # noqa: BLE001 - hook must never block the sync pipeline
        logger.warning("post-sync quality audit hook failed (swallowed): %s", exc)
        return {"status": "failed", "error": str(exc)}
