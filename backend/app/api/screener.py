"""Phase O: read-only stock screener over disclosed mock/AKShare market bars.

Pure SQL + arithmetic over normalized ``market_bars`` (adjust_type=none, not conflict,
disclosed) and ``securities``. No network, no provider calls, no trading. Filters:
board type (incl. optional ST), change range, N-day momentum, above MA20.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.research import _latest_bar, _prev_bar
from app.db.models import MarketBar, ScreenerPreset, SecurityMaster
from app.domain.factor_score import (
    DEFAULT_FACTOR_WEIGHTS,
    FACTOR_NOTE,
    FactorInput,
    normalize_factor_weights,
    score_factor_universe,
)
from app.domain.market_rules import detect_board_type, detect_st
from app.domain.screener import (
    ScreenerCandidate,
    paginate,
    screen_score,
    sort_candidates,
)

router = APIRouter(tags=["screener"])

SCREENER_NOTE = (
    "选股器仅对已入库的标准化日线做只读筛选（不含实时行情，不主动联网、不触发交易或账本修改）。"
    "涨跌幅、N 日动量、MA20 均基于未复权收盘价（quality_status=ok 且非冲突、已披露）。"
)
FACTOR_SERIES_LIMIT = 61


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _parse_custom_weights(raw: str | None) -> dict[str, float] | None:
    """Parse optional `weights` JSON query into normalized factor weights (0~1)."""
    if raw is None or not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise _error(422, "validation_error", "weights 必须是合法 JSON 对象") from exc
    if not isinstance(parsed, dict):
        raise _error(422, "validation_error", "weights 必须是 JSON 对象")
    try:
        return normalize_factor_weights(parsed)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


class ScreenerFilterInput(BaseModel):
    """Filter payload shared by scoring + saved presets (strict whitelist)."""

    model_config = ConfigDict(extra="forbid")

    board: str | None = None
    include_st: bool = True
    only_st: bool = False
    change_min: float | None = None
    change_max: float | None = None
    momentum_days: int = Field(default=20, ge=1, le=250)
    momentum_min: float | None = None
    momentum_max: float | None = None
    above_ma20: bool | None = None
    industry: str | None = None


class ScreenerScoreRequest(ScreenerFilterInput):
    weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_FACTOR_WEIGHTS))
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class ScreenerItemOut(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    board_type: str
    is_st: bool
    industry: str | None = None
    latest_close: float | None = None
    latest_trade_date: date | None = None
    change_pct: float | None = None
    momentum_pct: float | None = None
    ma20: float | None = None
    above_ma20: bool | None = None
    volume: float | None = None
    score: float | None = None
    quality_status: str | None = None


class ScreenerScoreItemOut(ScreenerItemOut):
    factor_scores: dict[str, float] = Field(default_factory=dict)
    factor_raw: dict[str, float | None] = Field(default_factory=dict)
    total_score: float = 0.0
    rank: int = 0


class ScreenerResponse(BaseModel):
    items: list[ScreenerItemOut]
    total: int
    limit: int
    offset: int
    as_of: date | None = None
    weights: dict[str, float] = Field(default_factory=dict)
    filters: dict[str, object] = {}
    note: str = SCREENER_NOTE


class ScreenerScoreResponse(BaseModel):
    items: list[ScreenerScoreItemOut]
    total: int
    limit: int
    offset: int
    as_of: date | None = None
    weights: dict[str, float] = Field(default_factory=dict)
    filters: dict[str, object] = {}
    note: str = FACTOR_NOTE


class ScreenerPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    filters_json: dict[str, Any] = Field(default_factory=dict)
    weights_json: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_FACTOR_WEIGHTS))


class ScreenerPresetOut(BaseModel):
    id: int
    name: str
    filters_json: dict[str, Any] = Field(default_factory=dict)
    weights_json: dict[str, float] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


@router.get("/market/screener", response_model=ScreenerResponse)
def market_screener(
    board: str | None = Query(default=None, description="MAIN / GEM / STAR / BSE，或 ALL"),
    include_st: bool = Query(default=True),
    only_st: bool = Query(default=False),
    change_min: float | None = Query(default=None),
    change_max: float | None = Query(default=None),
    momentum_days: int = Query(default=20, ge=1, le=250),
    momentum_min: float | None = Query(default=None),
    momentum_max: float | None = Query(default=None),
    above_ma20: bool | None = Query(default=None),
    industry: str | None = Query(default=None),
    sort: str = Query(default="change_pct", description="change_pct|momentum_pct|close|score"),
    order: str = Query(default="desc", description="asc|desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    weights: str | None = Query(
        default=None,
        description='可选自定义因子权重 JSON，如 {"momentum":40,"trend":30,"volume":20,"low_volatility":10}',
    ),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> ScreenerResponse:
    """Read-only screener over normalized daily bars (no network, deterministic)."""
    custom_weights = _parse_custom_weights(weights)
    securities = (
        db.execute(select(SecurityMaster).order_by(SecurityMaster.security_id)).scalars().all()
    )
    wanted_board = (board or "").strip().upper()
    if wanted_board == "ALL":
        wanted_board = ""
    records = _collect_candidates(
        db,
        board=board,
        include_st=include_st,
        only_st=only_st,
        change_min=change_min,
        change_max=change_max,
        momentum_days=momentum_days,
        momentum_min=momentum_min,
        momentum_max=momentum_max,
        above_ma20=above_ma20,
        industry=industry,
    )
    items: list[ScreenerCandidate] = [record[0] for record in records]
    if custom_weights is not None:
        factor_inputs = [
            FactorInput(
                security_id=candidate.security_id,
                closes=closes,
                volumes=volumes,
                code=candidate.code,
                name=candidate.name,
            )
            for candidate, closes, volumes, _ in records
        ]
        scores_by_id = {
            row.security_id: row.total_score
            for row in score_factor_universe(factor_inputs, custom_weights)
        }
        items = [replace(c, score=scores_by_id.get(c.security_id, c.score)) for c in items]

    total = len(items)
    reverse = order.lower() != "asc"
    key_name = sort if sort in {"change_pct", "momentum_pct", "close", "score"} else "change_pct"
    exchange_by_id = {s.security_id: s.exchange for s in securities}
    ordered = sort_candidates(items, sort=key_name, order=order)
    page = paginate(ordered, limit=limit, offset=offset)
    out_items = [
        ScreenerItemOut(
            security_id=c.security_id,
            code=c.code,
            exchange=exchange_by_id.get(c.security_id, ""),
            name=c.name,
            board_type=c.board_type,
            is_st=c.is_st,
            industry=c.industry,
            latest_close=c.latest_close,
            latest_trade_date=c.latest_trade_date,
            change_pct=c.change_pct,
            momentum_pct=c.momentum_pct,
            ma20=c.ma20,
            above_ma20=c.above_ma20,
            volume=c.volume,
            score=c.score,
            quality_status=c.quality_status,
        )
        for c in page
    ]
    return ScreenerResponse(
        items=out_items,
        total=total,
        limit=limit,
        offset=offset,
        as_of=max((c.latest_trade_date for c in page if c.latest_trade_date), default=None),
        weights={name: round(value, 6) for name, value in custom_weights.items()}
        if custom_weights is not None
        else {},
        filters={
            "board": wanted_board or "ALL",
            "include_st": include_st,
            "only_st": only_st,
            "change_min": change_min,
            "change_max": change_max,
            "momentum_days": momentum_days,
            "momentum_min": momentum_min,
            "momentum_max": momentum_max,
            "above_ma20": above_ma20,
            "industry": industry,
            "sort": key_name,
            "order": "desc" if reverse else "asc",
        },
    )


def _recent_series(db: Session, security_id: int, *, limit: int) -> tuple[list[float], list[float]]:
    """Recent trusted closes/volumes ascending (same filters as _latest_bar)."""
    stmt = (
        select(MarketBar.close, MarketBar.volume)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
        .order_by(MarketBar.trade_date.desc(), MarketBar.id.desc())
        .limit(limit)
    )
    pairs = [(float(close), float(volume)) for close, volume in db.execute(stmt).all()]
    pairs.reverse()
    return [p[0] for p in pairs], [p[1] for p in pairs]


def _collect_candidates(
    db: Session,
    *,
    board: str | None,
    include_st: bool,
    only_st: bool,
    change_min: float | None,
    change_max: float | None,
    momentum_days: int,
    momentum_min: float | None,
    momentum_max: float | None,
    above_ma20: bool | None,
    industry: str | None,
) -> list[tuple[ScreenerCandidate, list[float], list[float], SecurityMaster]]:
    """Read-only candidate collection shared by GET list + POST factor scoring."""
    securities = (
        db.execute(select(SecurityMaster).order_by(SecurityMaster.security_id)).scalars().all()
    )
    wanted_board = (board or "").strip().upper()
    if wanted_board == "ALL":
        wanted_board = ""
    out: list[tuple[ScreenerCandidate, list[float], list[float], SecurityMaster]] = []
    for sec in securities:
        if sec.security_type != "stock":
            continue
        is_st = detect_st(sec.name)
        if only_st and not is_st:
            continue
        if not include_st and is_st:
            continue
        board_type = detect_board_type(sec.code or "")
        if wanted_board and board_type != wanted_board:
            continue
        if industry and (sec.industry or "") != industry:
            continue

        latest = _latest_bar(db, sec.security_id)
        if latest is None:
            continue
        prev = _prev_bar(db, sec.security_id, latest.trade_date)
        change_pct: float | None = None
        if prev is not None and prev.close > 0:
            change_pct = round((latest.close - prev.close) / prev.close * 100, 2)

        closes, volumes = _recent_series(
            db, sec.security_id, limit=max(momentum_days, FACTOR_SERIES_LIMIT)
        )
        momentum_pct: float | None = None
        if len(closes) >= momentum_days + 1:
            base = closes[-(momentum_days + 1)]
            if base > 0:
                momentum_pct = round((closes[-1] - base) / base * 100, 2)
        ma20: float | None = None
        if len(closes) >= 20:
            ma20 = round(sum(closes[-20:]) / 20, 2)
        above: bool | None = None
        if ma20 is not None:
            above = latest.close > ma20

        if change_min is not None and (change_pct is None or change_pct < change_min):
            continue
        if change_max is not None and (change_pct is None or change_pct > change_max):
            continue
        if momentum_min is not None and (momentum_pct is None or momentum_pct < momentum_min):
            continue
        if momentum_max is not None and (momentum_pct is None or momentum_pct > momentum_max):
            continue
        if above_ma20 is not None and above is not above_ma20:
            continue

        candidate = ScreenerCandidate(
            security_id=sec.security_id,
            code=sec.code,
            name=sec.name,
            board_type=board_type,
            is_st=is_st,
            industry=sec.industry,
            latest_close=latest.close,
            latest_trade_date=latest.trade_date,
            change_pct=change_pct,
            momentum_pct=momentum_pct,
            ma20=ma20,
            above_ma20=above,
            volume=latest.volume,
            score=screen_score(change_pct, momentum_pct, above),
            quality_status=latest.quality_status,
        )
        out.append((candidate, closes, volumes, sec))
    return out


@router.post("/market/screener/score", response_model=ScreenerScoreResponse)
def market_screener_score(
    payload: ScreenerScoreRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> ScreenerScoreResponse:
    """Read-only cross-sectional multi-factor scoring over stored daily bars (no network)."""
    try:
        normalized_weights = normalize_factor_weights(payload.weights)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    records = _collect_candidates(
        db,
        board=payload.board,
        include_st=payload.include_st,
        only_st=payload.only_st,
        change_min=payload.change_min,
        change_max=payload.change_max,
        momentum_days=payload.momentum_days,
        momentum_min=payload.momentum_min,
        momentum_max=payload.momentum_max,
        above_ma20=payload.above_ma20,
        industry=payload.industry,
    )
    inputs = [
        FactorInput(
            security_id=candidate.security_id,
            closes=closes,
            volumes=volumes,
            code=candidate.code,
            name=candidate.name,
        )
        for candidate, closes, volumes, _ in records
    ]
    ranked = score_factor_universe(inputs, normalized_weights)
    by_id = {candidate.security_id: (candidate, sec) for candidate, _, _, sec in records}
    page = ranked[payload.offset : payload.offset + payload.limit]
    items: list[ScreenerScoreItemOut] = []
    for row in page:
        candidate, sec = by_id[row.security_id]
        raw = row.raw
        items.append(
            ScreenerScoreItemOut(
                security_id=candidate.security_id,
                code=candidate.code,
                exchange=sec.exchange,
                name=candidate.name,
                board_type=candidate.board_type,
                is_st=candidate.is_st,
                industry=candidate.industry,
                latest_close=candidate.latest_close,
                latest_trade_date=candidate.latest_trade_date,
                change_pct=candidate.change_pct,
                momentum_pct=candidate.momentum_pct,
                ma20=candidate.ma20,
                above_ma20=candidate.above_ma20,
                volume=candidate.volume,
                score=row.total_score,
                quality_status=candidate.quality_status,
                factor_scores=row.factor_scores,
                factor_raw={
                    "momentum_20_pct": raw.momentum_20_pct,
                    "momentum_60_pct": raw.momentum_60_pct,
                    "trend_ma20_pct": raw.trend_ma20_pct,
                    "trend_ma60_pct": raw.trend_ma60_pct,
                    "volume_ratio_5_20": raw.volume_ratio_5_20,
                    "volatility_20_ann_pct": raw.volatility_20_ann_pct,
                },
                total_score=row.total_score,
                rank=row.rank,
            )
        )
    return ScreenerScoreResponse(
        items=items,
        total=len(ranked),
        limit=payload.limit,
        offset=payload.offset,
        as_of=max((i.latest_trade_date for i in items if i.latest_trade_date), default=None),
        weights={name: round(value, 6) for name, value in normalized_weights.items()},
        filters=payload.model_dump(exclude={"weights", "limit", "offset"}),
        note=FACTOR_NOTE,
    )


# ---- Phase R: saved screener presets (configuration only; behind require_auth) ----


def _screener_preset_out(preset: ScreenerPreset) -> ScreenerPresetOut:
    return ScreenerPresetOut(
        id=preset.id,
        name=preset.name,
        filters_json=preset.filters_json or {},
        weights_json=preset.weights_json or {},
        created_at=preset.created_at,
        updated_at=preset.updated_at,
    )


@router.get("/market/screener/presets", response_model=list[ScreenerPresetOut])
def list_screener_presets(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[ScreenerPresetOut]:
    """List saved screener presets (newest first)."""
    rows = db.execute(select(ScreenerPreset).order_by(ScreenerPreset.id.desc())).scalars().all()
    return [_screener_preset_out(row) for row in rows]


@router.post("/market/screener/presets", response_model=ScreenerPresetOut, status_code=201)
def create_screener_preset(
    payload: ScreenerPresetCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> ScreenerPresetOut:
    """Save a screener preset (structured filters + normalized weights only)."""
    name = payload.name.strip()
    if not name:
        raise _error(422, "validation_error", "方案名称不能为空")
    try:
        filters = ScreenerFilterInput.model_validate(payload.filters_json).model_dump(
            exclude_none=True
        )
        weights = normalize_factor_weights(payload.weights_json)
    except (ValidationError, ValueError) as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    existing = (
        db.execute(select(ScreenerPreset).where(ScreenerPreset.name == name)).scalars().first()
    )
    if existing is not None:
        raise _error(409, "duplicate_preset", f"筛选方案名称已存在: {name}")
    preset = ScreenerPreset(
        name=name,
        filters_json=filters,
        weights_json={key: round(value, 6) for key, value in weights.items()},
    )
    db.add(preset)
    db.commit()
    db.refresh(preset)
    return _screener_preset_out(preset)


@router.delete("/market/screener/presets/{preset_id}")
def delete_screener_preset(
    preset_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict:
    """Delete a saved screener preset (configuration only, never ledger facts)."""
    preset = db.get(ScreenerPreset, preset_id)
    if preset is None:
        raise _error(404, "not_found", f"screener preset {preset_id} not found")
    db.delete(preset)
    db.commit()
    return {"deleted": True, "id": preset_id}
