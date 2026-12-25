"""Phase Y Stage 3: portfolio/single-asset stress-test API (auth required, pure simulation)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.db.models import MarketBar, SecurityMaster
from app.domain.export import render_csv
from app.domain.risk_stress import SCENARIO_ORDER, run_stress_test

router = APIRouter(tags=["research"])


class StressTestRequest(BaseModel):
    security_id: int = Field(ge=1)
    window: int = Field(default=60, ge=2, le=250)
    scenarios: list[str] | None = None
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    seed: int = Field(default=42, ge=0)


def _trusted_bars(db: Session, security_id: int) -> list[MarketBar]:
    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
            MarketBar.quality_status == "ok",
        )
        .order_by(MarketBar.trade_date)
    )
    return list(db.execute(stmt).scalars().all())


def _daily_returns(bars: list[MarketBar]) -> tuple[list[str], list[float]]:
    dates: list[str] = []
    returns: list[float] = []
    prev: float | None = None
    for b in bars:
        close = float(b.close)
        if prev is not None and prev > 0:
            dates.append(b.trade_date.isoformat())
            returns.append((close - prev) / prev)
        prev = close
    return dates, returns


def _compute(payload: StressTestRequest, db: Session) -> Any:
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "not_found",
                    "message": f"security {payload.security_id} not found",
                }
            },
        )
    bars = _trusted_bars(db, payload.security_id)
    dates, returns = _daily_returns(bars)
    if len(returns) < 2:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "no_market_data", "message": "可用日线不足以做压力测试"}},
        )
    scenarios = payload.scenarios or list(SCENARIO_ORDER)
    risk_free_rate = payload.risk_free_rate if payload.risk_free_rate is not None else 0.02
    try:
        result = run_stress_test(
            returns,
            dates=dates,
            scenarios=scenarios,
            window=payload.window,
            risk_free_rate=risk_free_rate,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "validation_error", "message": str(exc)}},
        ) from exc
    return sec, result


def _response_payload(result: Any) -> dict[str, Any]:
    return {
        "scenarios": [
            {
                "scenario": s.scenario,
                "label": s.label,
                "before": s.before,
                "after": s.after,
                "equity_curve": s.equity_curve,
            }
            for s in result.scenarios
        ],
        "rolling": result.rolling,
        "top_drawdowns": [
            {
                "start_date": ep.start_date,
                "trough_date": ep.trough_date,
                "recovery_date": ep.recovery_date,
                "depth_pct": ep.depth_pct,
                "duration_days": ep.duration_days,
                "recovery_days": ep.recovery_days,
                "recovered": ep.recovered,
            }
            for ep in result.top_drawdowns
        ],
        "window": result.window,
        "notice": result.notice,
    }


@router.post("/research/risk/stress-test")
def research_risk_stress_test(
    payload: StressTestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Run the 4 built-in stress scenarios on a symbol's trusted daily returns."""
    sec, result = _compute(payload, db)
    body = _response_payload(result)
    body["security_id"] = sec.security_id
    body["code"] = sec.code
    body["name"] = sec.name
    return body


@router.post("/research/risk/stress-test/export.csv")
def research_risk_stress_test_csv(
    payload: StressTestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the stress-test comparison table as a formula-safe UTF-8 (BOM) CSV."""
    sec, result = _compute(payload, db)
    headers = [
        "scenario",
        "label",
        "metric",
        "before",
        "after",
    ]
    metrics = [
        "total_return_pct",
        "annualized_return_pct",
        "sharpe_ratio",
        "max_drawdown_pct",
        "var_95",
        "cvar_95",
    ]
    rows = []
    for s in result.scenarios:
        for m in metrics:
            rows.append(
                [
                    s.scenario,
                    s.label,
                    m,
                    s.before.get(m),
                    s.after.get(m),
                ]
            )
    content = "\ufeff" + render_csv(headers, rows)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="stress_test_{sec.code}.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


# ---- F03: batch cross-symbol stress test comparison ----

MAX_BATCH_STRESS_SYMBOLS = 20


class BatchStressTestRequest(BaseModel):
    symbols: list[int] = Field(min_length=1, max_length=MAX_BATCH_STRESS_SYMBOLS)
    scenario: list[str] | None = None
    window: int = Field(default=60, ge=2, le=250)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    seed: int = Field(default=42, ge=0)


@router.post("/research/risk/stress-test/batch")
def research_risk_stress_test_batch(
    payload: BatchStressTestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Run stress scenarios across up to 20 symbols with per-symbol fault tolerance."""
    scenarios = payload.scenario or list(SCENARIO_ORDER)
    risk_free_rate = payload.risk_free_rate if payload.risk_free_rate is not None else 0.02
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for sid in dict.fromkeys(payload.symbols):
        try:
            sec = db.get(SecurityMaster, sid)
            if sec is None:
                errors.append({"security_id": sid, "error": "not_found"})
                continue
            dates, returns = _daily_returns(_trusted_bars(db, sid))
            if len(returns) < 2:
                errors.append({"security_id": sid, "error": "no_market_data"})
                continue
            result = run_stress_test(
                returns,
                dates=dates,
                scenarios=scenarios,
                window=payload.window,
                risk_free_rate=risk_free_rate,
                seed=payload.seed,
            )
            rows.append(
                {
                    "security_id": sid,
                    "code": sec.code,
                    "name": sec.name,
                    "scenarios": [
                        {
                            "scenario": s.scenario,
                            "label": s.label,
                            "after": s.after,
                        }
                        for s in result.scenarios
                    ],
                }
            )
        except Exception as exc:  # noqa: BLE001 - per-symbol fault tolerance
            errors.append({"security_id": sid, "error": f"{type(exc).__name__}: {exc}"})
    return {
        "requested": len(list(dict.fromkeys(payload.symbols))),
        "succeeded": len(rows),
        "failed": len(errors),
        "rows": rows,
        "errors": errors,
        "notice": "批量压力测试为纯参数冲击模拟，仅用于研究辅助，不构成投资建议。",
    }
