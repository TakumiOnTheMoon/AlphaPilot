"""Phase O: read-only stock screener over disclosed mock/AKShare market bars.

Pure SQL + arithmetic over normalized ``market_bars`` (adjust_type=none, not conflict,
disclosed) and ``securities``. No network, no provider calls, no trading. Filters:
board type (incl. optional ST), change range, N-day momentum, above MA20.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.research import _latest_bar, _prev_bar
from app.db.models import MarketBar, SecurityMaster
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


class ScreenerResponse(BaseModel):
    items: list[ScreenerItemOut]
    total: int
    limit: int
    offset: int
    as_of: date | None = None
    filters: dict[str, object] = {}
    note: str = SCREENER_NOTE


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
    db: Session = Depends(get_db),
) -> ScreenerResponse:
    """Read-only screener over normalized daily bars (no network, deterministic)."""
    securities = (
        db.execute(select(SecurityMaster).order_by(SecurityMaster.security_id)).scalars().all()
    )
    wanted_board = (board or "").strip().upper()
    if wanted_board == "ALL":
        wanted_board = ""

    items: list[ScreenerCandidate] = []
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

        closes = _recent_closes(db, sec.security_id, limit=max(momentum_days, 20) + 1)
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

        score = screen_score(change_pct, momentum_pct, above)
        items.append(
            ScreenerCandidate(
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
                score=score,
                quality_status=latest.quality_status,
            )
        )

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


def _recent_closes(db: Session, security_id: int, *, limit: int) -> list[float]:
    """Recent trusted closes ascending (same filters as _latest_bar)."""
    stmt = (
        select(MarketBar.close)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
        .order_by(MarketBar.trade_date.desc(), MarketBar.id.desc())
        .limit(limit)
    )
    rows = [float(v) for v in db.execute(stmt).scalars().all() if v is not None]
    rows.reverse()
    return rows
