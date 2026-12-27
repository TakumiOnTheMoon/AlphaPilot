"""F14/F15: cross-sectional multi-factor scorecard & validation APIs (read-only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.research import _signal_bars, _trusted_analytics_bars
from app.api.schemas import (
    FactorScoreRequest,
    FactorScoreResponse,
    FactorScoreRowOut,
    FactorValidationResponse,
)
from app.db.models import SecurityMaster, SymbolAnalyticsSnapshot, WatchlistItem
from app.domain.analytics import AnalyticsBar, compute_symbol_analytics
from app.domain.factor_engine import (
    FACTOR_ENGINE_NOTE,
    FACTOR_NAMES,
    compute_factor_quantile_validation,
    normalize_engine_weights,
    score_universe,
)
from app.domain.latest_signals import compute_latest_signals
from app.services.csv_export import safe_csv_response

router = APIRouter(tags=["research"])

MAX_FACTOR_SYMBOLS = 100


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=422 if status == 422 else status,
        detail={"error": {"code": code, "message": message}},
    )


def _metrics_for_security(db: Session, security_id: int) -> dict[str, Any]:
    """Latest persisted snapshot metrics, or deterministic computation from trusted bars."""
    snap = (
        db.execute(
            select(SymbolAnalyticsSnapshot)
            .where(SymbolAnalyticsSnapshot.symbol == str(security_id))
            .order_by(SymbolAnalyticsSnapshot.as_of_date.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if snap is not None and snap.metrics_json:
        return dict(snap.metrics_json)
    bars = _trusted_analytics_bars(db, security_id)
    if not bars:
        return {}
    analytics_bars = [
        AnalyticsBar(
            trade_date=b.trade_date.isoformat(), close=float(b.close), volume=float(b.volume or 0)
        )
        for b in bars
    ]
    return compute_symbol_analytics(str(security_id), analytics_bars).to_metrics_json()


def build_factor_rows(
    db: Session, *, symbols: list[int] | None = None, tag: str | None = None
) -> list[dict[str, Any]]:
    """Assemble 6-factor rows + RSI + recent return for a watchlist or explicit symbol set."""
    from app.services.batch_guards import enforce_batch_limit

    ids = list(dict.fromkeys(symbols)) if symbols else []
    if not ids:
        items = db.execute(select(WatchlistItem)).scalars().all()
        norm = tag.strip().lstrip("#").lower() if tag else None
        ids = [
            int(item.security_id)
            for item in items
            if norm is None or norm in [str(t).lower() for t in (item.tags_json or [])]
        ]
    if not ids:
        return []
    selected = enforce_batch_limit(ids, name="symbols", max_items=MAX_FACTOR_SYMBOLS)
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(selected)))
        .scalars()
        .all()
    }
    rows: list[dict[str, Any]] = []
    for sid in selected:
        sec = secs.get(sid)
        if sec is None:
            continue
        metrics = _metrics_for_security(db, sid)
        signal_bars = _signal_bars(db, sid)
        confluence = sum(
            1
            for s in compute_latest_signals(str(sid), signal_bars, execution_mode="stateless").items
            if s.status == "long"
        )
        closes = [float(b.close) for b in signal_bars]
        recent_return = (
            round((closes[-1] - closes[-21]) / closes[-21] * 100.0, 4)
            if len(closes) >= 21 and closes[-21] > 0
            else None
        )
        rows.append(
            {
                "symbol": str(sid),
                "code": sec.code,
                "name": sec.name,
                "rsi": metrics.get("rsi_14"),
                "recent_return_pct": recent_return,
                "factors": {
                    "trend_score": metrics.get("trend_score"),
                    "sharpe": metrics.get("sharpe_ratio"),
                    "annualized_volatility": metrics.get("annualized_volatility_pct"),
                    "max_drawdown": metrics.get("max_drawdown_pct"),
                    "alpha": metrics.get("alpha_annualized"),
                    "signal_confluence": confluence,
                },
            }
        )
    return rows


def score_factor_request(db: Session, payload: FactorScoreRequest) -> FactorScoreResponse:
    """Shared zero-side-effect scoring used by JSON and CSV endpoints."""
    try:
        normalize_engine_weights(payload.weights)
        result = score_universe(
            build_factor_rows(db, symbols=payload.symbols, tag=payload.tag),
            payload.weights,
            normalization=payload.normalization,
            filters=payload.filters,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    scored = sorted(result.scored_rows, key=lambda r: (-r["total_score"], r["symbol"]))
    return FactorScoreResponse(
        scored_rows=[FactorScoreRowOut(**row) for row in scored],
        filtered_out_count=result.filtered_out_count,
        factor_coverage=result.factor_coverage,
        weights=result.weights,
        normalization=result.normalization,
        filters=result.filters,
        notice=FACTOR_ENGINE_NOTE,
    )


@router.post("/research/factors/score", response_model=FactorScoreResponse)
def factor_scorecard(
    payload: FactorScoreRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> FactorScoreResponse:
    """Cross-sectional multi-factor scorecard over the watchlist (read-only, zero writes)."""
    return score_factor_request(db, payload)


# ---- F15: Top/Mid/Bottom quantile validation & scorecard CSV ----


@router.post("/research/factors/validate", response_model=FactorValidationResponse)
def factor_validate(
    payload: FactorScoreRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> FactorValidationResponse:
    """Validate factor-weight discrimination via Top/Mid/Bottom return groups (read-only)."""
    try:
        normalize_engine_weights(payload.weights)
        rows = build_factor_rows(db, symbols=payload.symbols, tag=payload.tag)
        result = score_universe(
            rows,
            payload.weights,
            normalization=payload.normalization,
            filters=payload.filters,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    recent_by_symbol = {str(r["symbol"]): r.get("recent_return_pct") for r in rows}
    enriched = [
        {**row, "recent_return_pct": recent_by_symbol.get(row["symbol"])}
        for row in result.scored_rows
    ]
    validation = compute_factor_quantile_validation(enriched)
    return FactorValidationResponse(
        has_validation=validation["has_validation"],
        reason=validation["reason"],
        total_symbols=validation["total_symbols"],
        groups=validation["groups"],
        top_vs_bottom_spread_pct=validation["top_vs_bottom_spread_pct"],
        notice=FACTOR_ENGINE_NOTE,
    )


@router.post("/research/factors/export.csv")
def factor_export_csv(
    payload: FactorScoreRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the factor scorecard as a formula-safe UTF-8 (BOM) CSV."""
    result = score_factor_request(db, payload)
    headers = ["rank", "symbol", "total_score", "passed_filters"]
    for factor in FACTOR_NAMES:
        headers.extend([f"{factor}_raw", f"{factor}_score"])
    rows = []
    for item in result.scored_rows:
        row: list[Any] = [
            item.rank,
            item.symbol,
            item.total_score,
            "true" if item.passed_filters else "false",
        ]
        for factor in FACTOR_NAMES:
            detail = item.factor_breakdown.get(factor) or {}
            row.extend([detail.get("raw"), detail.get("score")])
        rows.append(row)
    return safe_csv_response("factor_scorecard.csv", headers, rows)


# ---- F29: factor Rank IC diagnostics ----


class FactorICRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int] | None = Field(default=None, max_length=30)
    tag: str | None = Field(default=None, max_length=64)
    forward_returns_key: str = Field(default="fwd_return_20d", max_length=32)
    rows: list[dict[str, Any]] | None = Field(default=None, max_length=200)


@router.post("/research/factors/ic")
def factor_rank_ic(
    payload: FactorICRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Cross-sectional Spearman Rank IC diagnostics for the 6 canonical factors."""
    from app.domain.factor_engine import compute_factor_ic_summary

    req = payload or FactorICRequest()
    rows = req.rows
    if rows is None:
        rows = build_factor_rows(db, symbols=req.symbols, tag=req.tag)
        # Attach trailing realized 20-day return as diagnostic forward target.
        from app.db.models import MarketBar, SecurityMaster

        secs = {
            s.security_id: s.code or str(s.security_id)
            for s in db.execute(select(SecurityMaster)).scalars().all()
        }
        by_code: dict[str, float] = {}
        for sid, code in secs.items():
            bars = (
                db.execute(
                    select(MarketBar.close)
                    .where(MarketBar.security_id == sid)
                    .order_by(MarketBar.trade_date.desc())
                    .limit(21)
                )
                .scalars()
                .all()
            )
            if len(bars) == 21 and bars[-1] > 0:
                by_code[code] = (bars[0] - bars[-1]) / bars[-1]
        for row in rows:
            sym = str(row.get("symbol", ""))
            if sym in by_code:
                row[req.forward_returns_key] = by_code[sym]
    return compute_factor_ic_summary(rows, forward_returns_key=req.forward_returns_key)
