"""Phase B read-only research API: market overview, securities, bars, watchlists, data health.

Single-user local mode (no auth). Mock data only. All endpoints under `/api/v1`.
"""

from __future__ import annotations

import dataclasses
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.schemas import (
    AnalyticsLeaderboardResponse,
    AnalyticsLeaderboardRow,
    AnalyticsSnapshotDiffResponse,
    BarPoint,
    BarsResponse,
    CorrelationMatrixRequest,
    CorrelationMatrixResponse,
    CorrelationMatrixSummaryOut,
    CorrelationPairSummary,
    DataHealthResponse,
    DigestPreviewRequest,
    DigestPreviewResponse,
    JobRunOut,
    LatestSignalsResponse,
    MarketOverview,
    MarketSearchItem,
    MarketSearchResponse,
    ProviderHealthOut,
    SecurityDetail,
    SecurityListResponse,
    SecuritySummary,
    SignalMatrixRequest,
    SignalMatrixResponse,
    SignalMatrixRowOut,
    SnapshotBatchError,
    SnapshotBatchRequest,
    SnapshotBatchResponse,
    SnapshotBatchStatusResponse,
    StrategySignalOut,
    SymbolAnalyticsHistoryResponse,
    SymbolAnalyticsSnapshotOut,
    SymbolAnalyticsSnapshotRequest,
    WatchlistItemCreate,
    WatchlistItemOut,
    WatchlistItemUpdate,
    WatchlistOut,
    WatchlistTagsIn,
)
from app.core.config import get_settings
from app.db.models import (
    JobRun,
    MarketBar,
    SecurityMaster,
    SymbolAnalyticsSnapshot,
    SystemRuntimeEvent,
    Watchlist,
    WatchlistItem,
)
from app.domain.analytics import (
    ANALYTICS_NOTE,
    AnalyticsBar,
    compute_snapshot_diff,
    compute_symbol_analytics,
)
from app.domain.latest_signals import (
    LATEST_SIGNALS_NOTICE,
    SIGNAL_ORDER,
    SignalBar,
    SignalMatrixInput,
    compute_latest_signals,
    compute_signal_matrix,
)
from app.domain.watchlist_digest import (
    DIGEST_PREVIEW_NOTICE,
    build_watchlist_digest_preview,
)
from app.domain.watchlist_tags import (
    append_tags,
    normalize_note,
    normalize_tags,
    remove_tag,
)
from app.providers.factory import get_market_data_provider
from app.services.csv_export import safe_csv_response

router = APIRouter(tags=["research"])

MOCK_FLAG = True  # Phase B serves mock/demo data only (see AGENTS.md / ADR-0006)


# ---------- helpers ----------


def _expect(security_id: int, db: Session) -> SecurityMaster:
    sec = db.get(SecurityMaster, security_id)
    if sec is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"security {security_id} not found"}},
        )
    return sec


def _latest_bar(db: Session, security_id: int, as_of: datetime | None = None) -> MarketBar | None:
    """Latest normalized bar for a security. Respects as_of (point-in-time, ADR-0004)."""
    from app.domain.quality import is_point_in_time_available

    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
        )
        .order_by(MarketBar.trade_date.desc())
    )
    rows = db.execute(stmt).scalars().all()
    if as_of is None:
        return rows[0] if rows else None
    for bar in rows:
        if is_point_in_time_available(bar.disclosed_at, bar.business_time, as_of):
            return bar
    return None


def _prev_bar(db: Session, security_id: int, before: date) -> MarketBar | None:
    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.trade_date < before,
        )
        .order_by(MarketBar.trade_date.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def _summary(sec: SecurityMaster, db: Session) -> SecuritySummary:
    latest = _latest_bar(db, sec.security_id)
    change_pct = None
    if latest is not None:
        prev = _prev_bar(db, sec.security_id, latest.trade_date)
        if prev is not None and prev.close > 0:
            change_pct = round((latest.close - prev.close) / prev.close * 100, 2)
    return SecuritySummary(
        security_id=sec.security_id,
        code=sec.code,
        exchange=sec.exchange,
        name=sec.name,
        security_type=sec.security_type,
        listing_status=sec.listing_status,
        industry=sec.industry,
        latest_close=latest.close if latest else None,
        latest_trade_date=latest.trade_date if latest else None,
        change_pct=change_pct,
        quality_status=latest.quality_status if latest else None,
        source=latest.source if latest else None,
    )


def _bar_point(bar: MarketBar) -> BarPoint:
    return BarPoint(
        trade_date=bar.trade_date,
        open=bar.open,
        high=bar.high,
        low=bar.low,
        close=bar.close,
        volume=bar.volume,
        amount=bar.amount,
        adjust_type=bar.adjust_type,
        business_time=bar.business_time,
        disclosed_at=bar.disclosed_at,
        captured_at=bar.captured_at,
        source=bar.source,
        source_version=bar.source_version,
        revision=bar.revision,
        quality_status=bar.quality_status,
        is_conflict=bar.is_conflict,
    )


# ---------- market overview ----------


@router.get("/market/overview", response_model=MarketOverview)
def market_overview(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> MarketOverview:
    securities = db.execute(select(SecurityMaster)).scalars().all()
    indices = [s for s in securities if s.security_type == "index"]
    stocks = [s for s in securities if s.security_type != "index"]
    stock_summaries = [_summary(s, db) for s in stocks]
    movers = sorted(
        [s for s in stock_summaries if s.change_pct is not None],
        key=lambda s: abs(s.change_pct or 0),
        reverse=True,
    )[:8]

    latest_disclosed = db.execute(select(func.max(MarketBar.disclosed_at))).scalar()
    latest_trade = db.execute(select(func.max(MarketBar.trade_date))).scalar()
    quality_alert_count = (
        db.execute(
            select(func.count())
            .select_from(MarketBar)
            .where(MarketBar.quality_status != "ok", MarketBar.is_conflict.is_(False))
        ).scalar()
        or 0
    )
    conflict_count = (
        db.execute(
            select(func.count()).select_from(MarketBar).where(MarketBar.is_conflict.is_(True))
        ).scalar()
        or 0
    )
    last_job = db.execute(select(JobRun).order_by(JobRun.id.desc()).limit(1)).scalars().first()

    return MarketOverview(
        mock_data=MOCK_FLAG,
        universe_size=len(securities),
        index_count=len(indices),
        latest_disclosed_at=latest_disclosed,
        latest_trade_date=latest_trade,
        quality_alert_count=quality_alert_count,
        conflict_count=conflict_count,
        last_job_status=last_job.status if last_job else None,
        indices=[_summary(s, db) for s in indices],
        top_movers=movers,
    )


# ---------- securities search/list ----------


@router.get("/securities", response_model=SecurityListResponse)
def list_securities(
    q: str | None = Query(default=None, description="code or name fuzzy search"),
    market: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SecurityListResponse:
    stmt = select(SecurityMaster)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((SecurityMaster.code.ilike(like)) | (SecurityMaster.name.ilike(like)))
    if market:
        stmt = stmt.where(SecurityMaster.market == market)
    if industry:
        stmt = stmt.where(SecurityMaster.industry == industry)
    if status:
        stmt = stmt.where(SecurityMaster.listing_status == status)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = (
        db.execute(stmt.order_by(SecurityMaster.security_id).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return SecurityListResponse(
        items=[_summary(s, db) for s in rows], total=total, limit=limit, offset=offset
    )


@router.get("/market/search", response_model=MarketSearchResponse)
def market_search(
    q: str = Query(default="", max_length=64, description="本地代码/名称模糊搜索（零外网请求）"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> MarketSearchResponse:
    """Lightweight local security search over stored master data (max 10, no network)."""
    keyword = q.strip()
    if not keyword:
        return MarketSearchResponse(query="", items=[], total=0, limit=10)
    like = f"%{keyword}%"
    condition = (SecurityMaster.code.ilike(like)) | (SecurityMaster.name.ilike(like))
    total = (
        db.execute(select(func.count()).select_from(SecurityMaster).where(condition)).scalar() or 0
    )
    rows = (
        db.execute(
            select(SecurityMaster)
            .where(condition)
            .order_by(SecurityMaster.code, SecurityMaster.security_id)
            .limit(10)
        )
        .scalars()
        .all()
    )
    items: list[MarketSearchItem] = []
    for sec in rows:
        summary = _summary(sec, db)
        items.append(
            MarketSearchItem(
                security_id=sec.security_id,
                code=sec.code,
                exchange=sec.exchange,
                name=sec.name,
                security_type=sec.security_type,
                industry=sec.industry,
                latest_close=summary.latest_close,
                latest_trade_date=summary.latest_trade_date,
                change_pct=summary.change_pct,
                quality_status=summary.quality_status,
            )
        )
    return MarketSearchResponse(query=keyword, items=items, total=total, limit=10)


# ---------- security detail ----------


@router.get("/securities/{security_id}", response_model=SecurityDetail)
def security_detail(
    security_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SecurityDetail:
    sec = _expect(security_id, db)
    latest = _latest_bar(db, security_id)
    return SecurityDetail(
        security_id=sec.security_id,
        code=sec.code,
        exchange=sec.exchange,
        name=sec.name,
        security_type=sec.security_type,
        listing_status=sec.listing_status,
        industry=sec.industry,
        currency=sec.currency,
        listing_date=sec.listing_date,
        source=sec.source,
        latest=_bar_point(latest) if latest else None,
        quality_status=latest.quality_status if latest else None,
    )


# ---------- security bars (with as_of point-in-time) ----------


@router.get("/securities/{security_id}/bars", response_model=BarsResponse)
def security_bars(
    security_id: int,
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    adjust_type: str = Query(default="none"),
    as_of: datetime | None = Query(default=None, description="point-in-time (ADR-0004)"),
    limit: int = Query(default=500, ge=1, le=2000),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BarsResponse:
    from app.domain.quality import is_point_in_time_available

    _expect(security_id, db)
    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == adjust_type,
            MarketBar.is_conflict.is_(False),
        )
        .order_by(MarketBar.trade_date)
    )
    if start:
        stmt = stmt.where(MarketBar.trade_date >= start)
    if end:
        stmt = stmt.where(MarketBar.trade_date <= end)
    rows = db.execute(stmt).scalars().all()
    if as_of is not None:
        rows = [
            b for b in rows if is_point_in_time_available(b.disclosed_at, b.business_time, as_of)
        ]
    rows = rows[:limit]
    return BarsResponse(
        security_id=security_id,
        adjust_type=adjust_type,
        as_of=as_of,
        items=[_bar_point(b) for b in rows],
        total=len(rows),
    )


# ---------- watchlists ----------


def _default_watchlist(db: Session) -> Watchlist:
    wl = db.execute(select(Watchlist).where(Watchlist.is_default.is_(True))).scalars().first()
    if wl is None:
        wl = db.execute(select(Watchlist).order_by(Watchlist.id)).scalars().first()
    if wl is None:
        wl = Watchlist(name="Default", is_default=True)
        db.add(wl)
        db.flush()
    return wl


def _watchlist_item_out(item: WatchlistItem, sec: SecurityMaster, db: Session) -> WatchlistItemOut:
    summary = _summary(sec, db)
    tags = list(item.tags_json or [])
    return WatchlistItemOut(
        id=item.id,
        security_id=item.security_id,
        code=sec.code,
        exchange=sec.exchange,
        name=sec.name,
        industry=sec.industry,
        latest_close=summary.latest_close,
        change_pct=summary.change_pct,
        quality_status=summary.quality_status,
        sort_order=item.sort_order,
        note=item.note,
        tags=tags,
        tags_json=tags,
        added_at=item.added_at,
    )


@router.get("/watchlists", response_model=list[WatchlistOut])
def list_watchlists(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[WatchlistOut]:
    wls = db.execute(select(Watchlist).order_by(Watchlist.id)).scalars().all()
    out: list[WatchlistOut] = []
    for wl in wls:
        items = (
            db.execute(
                select(WatchlistItem)
                .where(WatchlistItem.watchlist_id == wl.id)
                .order_by(WatchlistItem.sort_order, WatchlistItem.id)
            )
            .scalars()
            .all()
        )
        item_outs = []
        for it in items:
            sec = db.get(SecurityMaster, it.security_id)
            if sec is not None:
                item_outs.append(_watchlist_item_out(it, sec, db))
        out.append(WatchlistOut(id=wl.id, name=wl.name, is_default=wl.is_default, items=item_outs))
    return out


@router.post("/watchlists/items", response_model=WatchlistItemOut, status_code=201)
def add_watchlist_item(
    payload: WatchlistItemCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> WatchlistItemOut:
    sec = _expect(payload.security_id, db)
    try:
        note = normalize_note(payload.note)
        tags = normalize_tags(payload.tags)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"error": {"code": "validation_error", "message": str(exc)}}
        ) from exc
    wl = _default_watchlist(db)
    existing = (
        db.execute(
            select(WatchlistItem).where(
                WatchlistItem.watchlist_id == wl.id, WatchlistItem.security_id == sec.security_id
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        if payload.note is not None:
            existing.note = note
        if payload.tags:
            existing.tags_json = append_tags(existing.tags_json or [], tags)
        db.commit()
        return _watchlist_item_out(existing, sec, db)
    item = WatchlistItem(
        watchlist_id=wl.id,
        security_id=sec.security_id,
        sort_order=payload.sort_order,
        note=note,
        tags_json=tags,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(item, sec, db)


def _expect_watchlist_item(item_id: int, db: Session) -> WatchlistItem:
    item = db.get(WatchlistItem, item_id)
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {"code": "not_found", "message": f"watchlist item {item_id} not found"}
            },
        )
    return item


@router.patch("/watchlists/items/{item_id}", response_model=WatchlistItemOut)
def update_watchlist_item(
    item_id: int,
    payload: WatchlistItemUpdate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> WatchlistItemOut:
    """Update note/tags for a watchlist item (configuration only, never ledger/trades)."""
    item = _expect_watchlist_item(item_id, db)
    sec = _expect(item.security_id, db)
    try:
        if "note" in payload.model_fields_set:
            item.note = normalize_note(payload.note)
        if payload.tags is not None:
            item.tags_json = normalize_tags(payload.tags)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"error": {"code": "validation_error", "message": str(exc)}}
        ) from exc
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(item, sec, db)


@router.post("/watchlists/items/{item_id}/tags", response_model=WatchlistItemOut)
def append_watchlist_item_tags(
    item_id: int,
    payload: WatchlistTagsIn,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> WatchlistItemOut:
    """Append tags to a watchlist item (deduped, max 8)."""
    item = _expect_watchlist_item(item_id, db)
    sec = _expect(item.security_id, db)
    try:
        added = normalize_tags(payload.tags)
        item.tags_json = append_tags(item.tags_json or [], added)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"error": {"code": "validation_error", "message": str(exc)}}
        ) from exc
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(item, sec, db)


@router.delete("/watchlists/items/{item_id}/tags/{tag}", response_model=WatchlistItemOut)
def delete_watchlist_item_tag(
    item_id: int,
    tag: str,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> WatchlistItemOut:
    """Remove a single tag from a watchlist item."""
    item = _expect_watchlist_item(item_id, db)
    sec = _expect(item.security_id, db)
    try:
        item.tags_json = remove_tag(item.tags_json or [], tag)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"error": {"code": "validation_error", "message": str(exc)}}
        ) from exc
    db.commit()
    db.refresh(item)
    return _watchlist_item_out(item, sec, db)


@router.delete("/watchlists/items/{item_id}", status_code=200)
def delete_watchlist_item(
    item_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict:
    item = db.get(WatchlistItem, item_id)
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {"code": "not_found", "message": f"watchlist item {item_id} not found"}
            },
        )
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": item_id}


# ---------- data health ----------


@router.get("/data-health", response_model=DataHealthResponse)
def data_health(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DataHealthResponse:
    settings = get_settings()
    provider = get_market_data_provider()
    hs = provider.health_check()
    runs = db.execute(select(JobRun).order_by(JobRun.id.desc()).limit(10)).scalars().all()
    quality_alert_count = (
        db.execute(
            select(func.count())
            .select_from(MarketBar)
            .where(MarketBar.quality_status != "ok", MarketBar.is_conflict.is_(False))
        ).scalar()
        or 0
    )
    conflict_count = (
        db.execute(
            select(func.count()).select_from(MarketBar).where(MarketBar.is_conflict.is_(True))
        ).scalar()
        or 0
    )
    latest_disclosed = db.execute(select(func.max(MarketBar.disclosed_at))).scalar()
    trusted_filter = (
        MarketBar.adjust_type == "none",
        MarketBar.is_conflict.is_(False),
        MarketBar.disclosed_at.is_not(None),
        MarketBar.quality_status == "ok",
    )
    total_bar_count = db.execute(select(func.count()).select_from(MarketBar)).scalar() or 0
    trusted_bar_count = (
        db.execute(select(func.count()).select_from(MarketBar).where(*trusted_filter)).scalar() or 0
    )
    stock_count = (
        db.execute(
            select(func.count())
            .select_from(SecurityMaster)
            .where(SecurityMaster.security_type == "stock")
        ).scalar()
        or 0
    )
    analysis_ready_symbols = len(
        db.execute(
            select(MarketBar.security_id)
            .where(*trusted_filter)
            .group_by(MarketBar.security_id)
            .having(func.count() >= 61)
        )
        .scalars()
        .all()
    )
    latest_trade_date = db.execute(
        select(func.max(MarketBar.trade_date)).where(*trusted_filter)
    ).scalar()
    diag = getattr(provider, "diagnostics", {}) or {}
    return DataHealthResponse(
        mock_data=settings.is_mock_provider,
        active_provider_mode=settings.market_data_provider,
        provider=ProviderHealthOut(
            name=getattr(provider, "name", settings.market_data_provider),
            healthy=hs.healthy,
            message=hs.message,
            is_mock=settings.is_mock_provider,
            usage_boundary=getattr(provider, "usage_boundary", None),
            capabilities=dataclasses.asdict(provider.capabilities),
            diagnostics={
                "last_error": diag.get("last_error"),
                "calls": diag.get("calls", 0),
                "failures": diag.get("failures", 0),
            },
        ),
        job_runs=[
            JobRunOut(
                id=r.id,
                job_name=r.job_name,
                status=r.status,
                attempt=r.attempt,
                started_at=r.started_at,
                finished_at=r.finished_at,
                rows_processed=r.rows_processed,
                error=r.error,
            )
            for r in runs
        ],
        quality_alert_count=quality_alert_count,
        conflict_count=conflict_count,
        latest_disclosed_at=latest_disclosed,
        stock_count=stock_count,
        trusted_bar_count=trusted_bar_count,
        quality_ok_pct=(
            round(trusted_bar_count / total_bar_count * 100, 2) if total_bar_count > 0 else None
        ),
        analysis_ready_symbols=analysis_ready_symbols,
        latest_trade_date=latest_trade_date,
    )


# ---------- Phase W: per-symbol analytics snapshots ----------


def _analytics_symbol(symbol: str) -> int:
    """Parse the `{symbol}` path segment as a security_id (numeric)."""
    try:
        return int(symbol)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"symbol {symbol} not found"}},
        ) from exc


def _trusted_analytics_bars(db: Session, security_id: int) -> list[MarketBar]:
    """Trusted daily bars for a security (quality ok, not conflict, disclosed), ascending."""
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


def _snapshot_out(
    snap: SymbolAnalyticsSnapshot,
) -> SymbolAnalyticsSnapshotOut:
    return SymbolAnalyticsSnapshotOut(
        id=snap.id,
        symbol=snap.symbol,
        as_of_date=snap.as_of_date,
        metrics_json=snap.metrics_json or {},
        data_source=snap.data_source,
        benchmark_symbol=snap.benchmark_symbol,
        alpha_annualized=snap.alpha_annualized,
        correlation_to_benchmark=snap.correlation_to_benchmark,
        benchmark_window_days=snap.benchmark_window_days,
        created_at=snap.created_at,
        updated_at=snap.updated_at,
        notice=ANALYTICS_NOTE,
    )


def _compute_and_upsert_snapshot(
    db: Session,
    security_id: int,
    *,
    benchmark_security_id: int | None = None,
    benchmark_symbol: str | None = None,
) -> SymbolAnalyticsSnapshot:
    """Compute a snapshot for a security and idempotently upsert by (symbol, as_of_date)."""
    bars = _trusted_analytics_bars(db, security_id)
    if not bars:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {
                    "code": "no_market_data",
                    "message": f"security {security_id} has no trusted daily bars",
                }
            },
        )
    analytics_bars = [
        AnalyticsBar(
            trade_date=b.trade_date.isoformat(), close=float(b.close), volume=float(b.volume or 0)
        )
        for b in bars
    ]
    bench_bars: list[AnalyticsBar] | None = None
    resolved_benchmark_symbol = benchmark_symbol
    if benchmark_security_id is not None:
        bench_rows = _trusted_analytics_bars(db, benchmark_security_id)
        if bench_rows:
            bench_bars = [
                AnalyticsBar(
                    trade_date=b.trade_date.isoformat(),
                    close=float(b.close),
                    volume=float(b.volume or 0),
                )
                for b in bench_rows
            ]
            resolved_benchmark_symbol = benchmark_symbol or str(benchmark_security_id)
    analytics = compute_symbol_analytics(
        str(security_id),
        analytics_bars,
        benchmark_bars=bench_bars,
        benchmark_symbol=resolved_benchmark_symbol,
    )
    as_of = bars[-1].trade_date
    metrics = analytics.to_metrics_json()
    source = bars[-1].source or "mock"
    existing = db.execute(
        select(SymbolAnalyticsSnapshot).where(
            SymbolAnalyticsSnapshot.symbol == str(security_id),
            SymbolAnalyticsSnapshot.as_of_date == as_of,
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.metrics_json = metrics
        existing.data_source = source
        existing.benchmark_symbol = analytics.benchmark_symbol
        existing.alpha_annualized = analytics.alpha_annualized
        existing.correlation_to_benchmark = analytics.correlation_to_benchmark
        existing.benchmark_window_days = analytics.benchmark_window_days
        db.flush()
        snap = existing
    else:
        snap = SymbolAnalyticsSnapshot(
            symbol=str(security_id),
            as_of_date=as_of,
            metrics_json=metrics,
            data_source=source,
            benchmark_symbol=analytics.benchmark_symbol,
            alpha_annualized=analytics.alpha_annualized,
            correlation_to_benchmark=analytics.correlation_to_benchmark,
            benchmark_window_days=analytics.benchmark_window_days,
        )
        db.add(snap)
        db.flush()
    db.commit()
    db.refresh(snap)
    return snap


def _resolve_benchmark_security_id(db: Session, benchmark_symbol: str | None) -> int | None:
    """Resolve an optional benchmark symbol to a security_id (numeric id or code match)."""
    if not benchmark_symbol:
        return None
    text = benchmark_symbol.strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    sec = db.execute(
        select(SecurityMaster).where(SecurityMaster.code == text.upper()).limit(1)
    ).scalar_one_or_none()
    if sec is not None:
        return sec.security_id
    sec = db.execute(
        select(SecurityMaster).where(SecurityMaster.code == text).limit(1)
    ).scalar_one_or_none()
    return sec.security_id if sec is not None else None


@router.post(
    "/research/{symbol}/analytics/snapshot",
    response_model=SymbolAnalyticsSnapshotOut,
    status_code=201,
)
def create_symbol_analytics_snapshot(
    symbol: str,
    benchmark_symbol: str | None = Query(default=None, description="optional benchmark code"),
    body: SymbolAnalyticsSnapshotRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SymbolAnalyticsSnapshotOut:
    """Compute and persist today's analytics snapshot for a symbol (idempotent upsert)."""
    security_id = _analytics_symbol(symbol)
    _expect(security_id, db)
    bench_symbol = benchmark_symbol or (body.benchmark_symbol if body else None)
    bench_id = _resolve_benchmark_security_id(db, bench_symbol)
    snap = _compute_and_upsert_snapshot(
        db,
        security_id,
        benchmark_security_id=bench_id,
        benchmark_symbol=bench_symbol.strip() if bench_symbol else None,
    )
    return _snapshot_out(snap)


@router.get(
    "/research/{symbol}/analytics/history",
    response_model=SymbolAnalyticsHistoryResponse,
)
def get_symbol_analytics_history(
    symbol: str,
    limit: int = Query(default=30, ge=1, le=180),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SymbolAnalyticsHistoryResponse:
    """Return the persisted analytics snapshot history for a symbol."""
    security_id = _analytics_symbol(symbol)
    _expect(security_id, db)
    order_col = (
        SymbolAnalyticsSnapshot.as_of_date.asc()
        if order == "asc"
        else SymbolAnalyticsSnapshot.as_of_date.desc()
    )
    rows = list(
        db.execute(
            select(SymbolAnalyticsSnapshot)
            .where(SymbolAnalyticsSnapshot.symbol == str(security_id))
            .order_by(order_col)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return SymbolAnalyticsHistoryResponse(
        symbol=str(security_id),
        items=[_snapshot_out(r) for r in rows],
        total=len(rows),
        limit=limit,
        notice=ANALYTICS_NOTE,
    )


# ---------- Phase X Stage 4: batch analytics snapshot refresh ----------

SNAPSHOT_BATCH_NOTE = (
    "批量分析快照刷新：对多个标的复用同一分析函数并幂等 upsert；"
    "使用 PostgreSQL advisory lock 防并发重入，单标的失败记录到 errors[] 不中断整体。"
    "仅研究辅助，不构成投资建议。"
)


@router.post("/research/snapshots/batch", response_model=SnapshotBatchResponse)
def batch_analytics_snapshots(
    payload: SnapshotBatchRequest | None = None,
    symbols: str | None = Query(default=None, description="comma-separated security_ids"),
    tag: str | None = Query(default=None, description="watchlist tag filter"),
    benchmark_symbol: str | None = Query(default=None),
    dry_run: bool = Query(default=False),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SnapshotBatchResponse:
    """Batch compute+upsert analytics snapshots (advisory-lock guarded, per-symbol tolerant)."""
    from app.services.batch_guards import enforce_batch_limit
    from app.services.snapshot_batch import run_snapshot_batch

    body = payload or SnapshotBatchRequest()
    sym_list: list[int] | None = None
    if symbols:
        sym_list = [int(s) for s in symbols.split(",") if s.strip().isdigit()]
    if body.symbols:
        sym_list = list(body.symbols)
    if sym_list is not None:
        sym_list = enforce_batch_limit(sym_list, name="symbols", max_items=20)
    eff_tag = tag or body.tag
    eff_benchmark = benchmark_symbol or body.benchmark_symbol
    eff_dry_run = bool(dry_run or body.dry_run)
    outcome = run_snapshot_batch(
        symbols=sym_list,
        tag=eff_tag,
        benchmark_symbol=eff_benchmark,
        dry_run=eff_dry_run,
    )
    return SnapshotBatchResponse(
        status=outcome.status,
        dry_run=outcome.dry_run,
        lock_acquired=outcome.lock_acquired,
        requested=outcome.requested,
        succeeded=outcome.succeeded,
        failed=outcome.failed,
        skipped=outcome.skipped,
        targets=outcome.targets,
        errors=[SnapshotBatchError(**e) for e in outcome.errors],
        results=outcome.results,
        run_id=outcome.run_id,
        duration_ms=outcome.duration_ms,
        details=outcome.details,
        notice=SNAPSHOT_BATCH_NOTE,
    )


@router.get("/research/snapshots/batch/status", response_model=SnapshotBatchStatusResponse)
def batch_analytics_snapshots_status(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SnapshotBatchStatusResponse:
    """Most recent batch snapshot job summary (for UI display)."""
    from app.services.snapshot_batch import latest_batch_run

    run = latest_batch_run(db)
    if run is None:
        return SnapshotBatchStatusResponse(has_run=False, notice=SNAPSHOT_BATCH_NOTE)
    return SnapshotBatchStatusResponse(
        has_run=True,
        status=run.status,
        run_id=run.id,
        trigger_type=run.trigger_type,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        records_added=run.records_added,
        error_message=run.error_message,
        details=run.details_json or {},
        notice=SNAPSHOT_BATCH_NOTE,
    )


# ---------- F02: cross-symbol analytics leaderboard ----------

LEADERBOARD_SORT_FIELDS: dict[str, str] = {
    "trend_score": "trend_score",
    "sharpe": "sharpe_ratio",
    "annualized_volatility": "annualized_volatility_pct",
    "max_drawdown": "max_drawdown_pct",
    "beta": "beta",
}


def _leaderboard_response(
    *,
    sort_by: str,
    order: str,
    tag: str | None,
    limit: int,
    db: Session,
) -> AnalyticsLeaderboardResponse:
    """Shared leaderboard query/filter used by both JSON and CSV export (F06)."""
    if sort_by not in LEADERBOARD_SORT_FIELDS:
        raise HTTPException(
            status_code=422,
            detail={
                "error": {"code": "validation_error", "message": f"不支持的排序字段: {sort_by}"}
            },
        )
    # Optional watchlist tag filter -> security_id whitelist.
    allowed_ids: set[int] | None = None
    if tag:
        norm = tag.strip().lstrip("#").lower()
        items = db.execute(select(WatchlistItem)).scalars().all()
        allowed_ids = {
            int(item.security_id)
            for item in items
            if norm in [str(t).lower() for t in (item.tags_json or [])]
        }
        if not allowed_ids:
            return AnalyticsLeaderboardResponse(
                sort_by=sort_by, order=order, tag=tag, limit=limit, total=0, items=[]
            )

    # Latest snapshot per symbol via grouped max(as_of_date).
    latest_dates = db.execute(
        select(
            SymbolAnalyticsSnapshot.symbol, func.max(SymbolAnalyticsSnapshot.as_of_date)
        ).group_by(SymbolAnalyticsSnapshot.symbol)
    ).all()
    if not latest_dates:
        return AnalyticsLeaderboardResponse(
            sort_by=sort_by, order=order, tag=tag, limit=limit, total=0, items=[]
        )
    pairs = [(str(sym), d) for sym, d in latest_dates if d is not None]
    stmt = select(SymbolAnalyticsSnapshot).where(
        tuple_(SymbolAnalyticsSnapshot.symbol, SymbolAnalyticsSnapshot.as_of_date).in_(pairs)
    )
    snapshots = list(db.execute(stmt).scalars().all())
    secs = {s.security_id: s for s in db.execute(select(SecurityMaster)).scalars().all()}
    metric_key = LEADERBOARD_SORT_FIELDS[sort_by]
    rows: list[AnalyticsLeaderboardRow] = []
    for snap in snapshots:
        try:
            sid = int(snap.symbol)
        except ValueError:
            continue
        if allowed_ids is not None and sid not in allowed_ids:
            continue
        sec = secs.get(sid)
        metrics = snap.metrics_json or {}
        value = metrics.get(metric_key)
        if value is None and sort_by in ("beta", "alpha_annualized"):
            value = getattr(snap, sort_by, None)
        rows.append(
            AnalyticsLeaderboardRow(
                symbol=snap.symbol,
                security_id=sid,
                code=sec.code if sec else None,
                name=sec.name if sec else None,
                as_of_date=snap.as_of_date,
                trend_score=metrics.get("trend_score"),
                sharpe_ratio=metrics.get("sharpe_ratio"),
                annualized_volatility_pct=metrics.get("annualized_volatility_pct"),
                max_drawdown_pct=metrics.get("max_drawdown_pct"),
                beta=metrics.get("beta"),
                alpha_annualized=snap.alpha_annualized,
                correlation_to_benchmark=snap.correlation_to_benchmark,
                benchmark_symbol=snap.benchmark_symbol,
                data_source=snap.data_source,
            )
        )
    reverse = order == "desc"
    rows.sort(
        key=lambda r: (
            float(getattr(r, metric_key)) if getattr(r, metric_key) is not None else float("-inf"),
            r.symbol,
        ),
        reverse=reverse,
    )
    return AnalyticsLeaderboardResponse(
        sort_by=sort_by,
        order=order,
        tag=tag,
        limit=limit,
        total=len(rows),
        items=rows[:limit],
        notice=ANALYTICS_NOTE,
    )


# ---------- F05: single-symbol analytics snapshot diff ----------


@router.get("/research/{symbol}/analytics/diff", response_model=AnalyticsSnapshotDiffResponse)
def symbol_analytics_diff(
    symbol: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AnalyticsSnapshotDiffResponse:
    """Compare two persisted snapshots of a symbol (defaults to the latest two)."""
    from app.domain.analytics import compute_snapshot_diff

    security_id = _analytics_symbol(symbol)
    _expect(security_id, db)
    stmt = select(SymbolAnalyticsSnapshot).where(SymbolAnalyticsSnapshot.symbol == str(security_id))
    if from_date is not None:
        stmt = stmt.where(SymbolAnalyticsSnapshot.as_of_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(SymbolAnalyticsSnapshot.as_of_date <= to_date)
    rows = list(
        db.execute(stmt.order_by(SymbolAnalyticsSnapshot.as_of_date.desc())).scalars().all()
    )
    if len(rows) < 2:
        return AnalyticsSnapshotDiffResponse(
            symbol=str(security_id),
            has_diff=False,
            from_date=rows[0].as_of_date if rows else None,
            to_date=rows[0].as_of_date if rows else None,
        )
    after, before = rows[0], rows[1]
    before_metrics = before.metrics_json or {}
    after_metrics = after.metrics_json or {}
    return AnalyticsSnapshotDiffResponse(
        symbol=str(security_id),
        has_diff=True,
        from_date=before.as_of_date,
        to_date=after.as_of_date,
        before=before_metrics,
        after=after_metrics,
        delta=compute_snapshot_diff(before_metrics, after_metrics),
    )


@router.get("/research/analytics/leaderboard", response_model=AnalyticsLeaderboardResponse)
def analytics_leaderboard(
    sort_by: str = Query(
        default="trend_score",
        description="trend_score|sharpe|annualized_volatility|max_drawdown|beta",
    ),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    tag: str | None = Query(default=None, description="optional watchlist tag filter"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AnalyticsLeaderboardResponse:
    """Aggregate each symbol's latest snapshot into a sortable leaderboard (auth required)."""
    return _leaderboard_response(sort_by=sort_by, order=order, tag=tag, limit=limit, db=db)


# ---- F06: leaderboard CSV export + latest 5-strategy signal summary ----


@router.get("/research/analytics/leaderboard/export.csv")
def analytics_leaderboard_export_csv(
    sort_by: str = Query(
        default="trend_score",
        description="trend_score|sharpe|annualized_volatility|max_drawdown|beta",
    ),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    tag: str | None = Query(default=None, description="optional watchlist tag filter"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the current leaderboard view as a formula-safe UTF-8 (BOM) CSV."""
    result = _leaderboard_response(sort_by=sort_by, order=order, tag=tag, limit=limit, db=db)
    headers = [
        "symbol",
        "security_id",
        "code",
        "name",
        "as_of_date",
        "trend_score",
        "sharpe_ratio",
        "annualized_volatility_pct",
        "max_drawdown_pct",
        "beta",
        "alpha_annualized",
        "correlation_to_benchmark",
        "benchmark_symbol",
        "data_source",
    ]
    rows = [
        [
            r.symbol,
            r.security_id,
            r.code,
            r.name,
            r.as_of_date,
            r.trend_score,
            r.sharpe_ratio,
            r.annualized_volatility_pct,
            r.max_drawdown_pct,
            r.beta,
            r.alpha_annualized,
            r.correlation_to_benchmark,
            r.benchmark_symbol,
            r.data_source,
        ]
        for r in result.items
    ]
    return safe_csv_response("analytics_leaderboard.csv", headers, rows)


@router.get("/research/{symbol}/signals/latest", response_model=LatestSignalsResponse)
def symbol_latest_signals(
    symbol: str,
    execution_mode: str = Query(default="stateless", pattern="^(stateless|stateful_event)$"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> LatestSignalsResponse:
    """Latest default-parameter target status across all 5 strategies (read-only)."""
    from app.services.signal_cache import (
        get_cached_signal,
        set_cached_signal,
        signal_cache_key,
    )

    cache_key = signal_cache_key("latest", [symbol], execution_mode)
    cached = get_cached_signal(cache_key)
    if cached is not None:
        return LatestSignalsResponse(**cached)
    security_id = _analytics_symbol(symbol)
    sec = _expect(security_id, db)
    bars = _trusted_analytics_bars(db, security_id)
    signal_bars = [
        SignalBar(
            trade_date=b.trade_date.isoformat(),
            close=float(b.close),
            high=float(b.high),
            low=float(b.low),
        )
        for b in bars
    ]
    outcome = compute_latest_signals(str(security_id), signal_bars, execution_mode=execution_mode)
    methodology_note = (
        "严格状态机口径：逐 bar 维护真实持仓状态（stateful_event），持仓不因滑窗过期被提前踢出；"
        if execution_mode == "stateful_event"
        else "无状态目标仓位口径：每根日线按可见窗口重算目标状态（stateless）；"
    ) + "仅基于最新可信日线与默认参数，不构成买卖指令。"
    response = LatestSignalsResponse(
        symbol=outcome.symbol,
        code=sec.code,
        name=sec.name,
        as_of_date=outcome.as_of_date,
        data_source=bars[-1].source if bars else None,
        execution_mode=execution_mode,
        methodology_note=methodology_note,
        items=[StrategySignalOut(**item.__dict__) for item in outcome.items],
        notice=LATEST_SIGNALS_NOTICE,
    )
    set_cached_signal(cache_key, response.model_dump())
    return response


# ---- F07: multi-symbol 5-strategy signal matrix ----


def _signal_bars(db: Session, security_id: int) -> list[SignalBar]:
    return [
        SignalBar(
            trade_date=b.trade_date.isoformat(),
            close=float(b.close),
            high=float(b.high),
            low=float(b.low),
        )
        for b in _trusted_analytics_bars(db, security_id)
    ]


def _signal_matrix_response(payload: SignalMatrixRequest, db: Session) -> SignalMatrixResponse:
    """Shared matrix computation for JSON + CSV endpoints (bounded by batch_guards)."""
    from app.services.batch_guards import enforce_batch_limit

    ids = list(dict.fromkeys(payload.symbols))
    if not ids:
        if payload.tag:
            norm = payload.tag.strip().lstrip("#").lower()
            items = db.execute(select(WatchlistItem)).scalars().all()
            ids = [
                int(item.security_id)
                for item in items
                if norm in [str(t).lower() for t in (item.tags_json or [])]
            ]
        else:
            ids = list(
                db.execute(select(SecurityMaster.security_id).order_by(SecurityMaster.security_id))
                .scalars()
                .all()
            )
    selected = enforce_batch_limit(ids, name="symbols", max_items=30)
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(selected)))
        .scalars()
        .all()
    }
    entries = [
        SignalMatrixInput(
            symbol=str(sid),
            bars=_signal_bars(db, sid),
            code=secs[sid].code,
            name=secs[sid].name,
        )
        for sid in selected
        if sid in secs
    ]
    result = compute_signal_matrix(entries, execution_mode=payload.execution_mode)
    return SignalMatrixResponse(
        execution_mode=result.execution_mode,
        items=[
            SignalMatrixRowOut(
                symbol=r.symbol,
                code=r.code,
                name=r.name,
                as_of_date=r.as_of_date,
                signals=[StrategySignalOut(**s.__dict__) for s in r.signals],
                long_count=r.long_count,
                flat_count=r.flat_count,
                insufficient_count=r.insufficient_count,
            )
            for r in result.items
        ],
        total_symbols=result.total_symbols,
        total_long=result.total_long,
        total_flat=result.total_flat,
        total_insufficient=result.total_insufficient,
        notice=result.notice,
    )


@router.post("/research/signals/matrix", response_model=SignalMatrixResponse)
def signal_matrix(
    payload: SignalMatrixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> SignalMatrixResponse:
    """Multi-symbol 5-strategy signal matrix with long-resonance ranking (read-only)."""
    from app.services.signal_cache import (
        get_cached_signal,
        set_cached_signal,
        signal_cache_key,
    )

    key_ids = (
        list(payload.symbols) if payload.symbols else ["__all__" if not payload.tag else "__tag__"]
    )
    cache_key = signal_cache_key("matrix", key_ids, payload.execution_mode, tag=payload.tag)
    cached = get_cached_signal(cache_key)
    if cached is not None:
        return SignalMatrixResponse(**cached)
    response = _signal_matrix_response(payload, db)
    set_cached_signal(cache_key, response.model_dump())
    return response


@router.post("/research/signals/matrix/export.csv")
def signal_matrix_export_csv(
    payload: SignalMatrixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the signal matrix as a formula-safe UTF-8 (BOM) CSV."""
    result = _signal_matrix_response(payload, db)
    headers = ["symbol", "long_count", *SIGNAL_ORDER]
    rows = [
        [
            r.symbol,
            r.long_count,
            *[
                next((s.status for s in r.signals if s.strategy == strategy), "insufficient_data")
                for strategy in SIGNAL_ORDER
            ],
        ]
        for r in result.items
    ]
    return safe_csv_response("signal_matrix.csv", headers, rows)


# ---- F09: multi-symbol return correlation matrix ----

CORRELATION_MATRIX_NOTE = (
    "基于已入库可信日线计算日收益率 Pearson 相关系数（对齐共同交易日）；"
    "重叠交易日 < 20 或方差为 0 的单元格返回 null。仅研究辅助，不构成投资建议，不写账本。"
)


def _correlation_matrix_response(
    payload: CorrelationMatrixRequest, db: Session
) -> CorrelationMatrixResponse:
    """Shared correlation computation for JSON + CSV endpoints (bounded by batch_guards)."""
    from app.domain.correlation import compute_correlation_analysis
    from app.services.batch_guards import enforce_batch_limit

    ids = enforce_batch_limit(
        list(dict.fromkeys(payload.symbols)), name="symbols", min_items=2, max_items=20
    )
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(ids)))
        .scalars()
        .all()
    }
    for sid in ids:
        if sid not in secs:
            raise HTTPException(
                status_code=404,
                detail={"error": {"code": "not_found", "message": f"security {sid} not found"}},
            )
    labels: list[str] = []
    returns_by_symbol: dict[str, dict[date, float]] = {}
    for sid in ids:
        label = secs[sid].code or str(sid)
        labels.append(label)
        bars = _trusted_analytics_bars(db, sid)[-(payload.lookback_days + 1) :]
        daily_returns: dict[date, float] = {}
        for i in range(1, len(bars)):
            prev_close = float(bars[i - 1].close)
            if prev_close > 0:
                daily_returns[bars[i].trade_date] = (float(bars[i].close) - prev_close) / prev_close
        returns_by_symbol[label] = daily_returns
    analysis = compute_correlation_analysis(
        returns_by_symbol, min_overlap=20, ordered_symbols=labels
    )
    summary = analysis.summary
    return CorrelationMatrixResponse(
        symbols=analysis.symbols,
        security_ids=list(ids),
        matrix=analysis.matrix,
        summary=CorrelationMatrixSummaryOut(
            avg_pairwise_corr=summary.avg_pairwise_corr,
            max_pair=CorrelationPairSummary(**summary.max_pair) if summary.max_pair else None,
            min_pair=CorrelationPairSummary(**summary.min_pair) if summary.min_pair else None,
            overlap_days=summary.overlap_days,
        ),
        overlap_days=analysis.overlap_days,
        lookback_days=payload.lookback_days,
        notice=CORRELATION_MATRIX_NOTE,
    )


@router.post("/research/correlation/matrix", response_model=CorrelationMatrixResponse)
def correlation_matrix(
    payload: CorrelationMatrixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CorrelationMatrixResponse:
    """Multi-symbol daily-return Pearson correlation matrix with summary metrics."""
    return _correlation_matrix_response(payload, db)


@router.post("/research/correlation/matrix/export.csv")
def correlation_matrix_export_csv(
    payload: CorrelationMatrixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the square correlation matrix as a formula-safe UTF-8 (BOM) CSV."""
    result = _correlation_matrix_response(payload, db)
    headers = ["symbol", *result.symbols]
    rows = [
        [label, *matrix_row]
        for label, matrix_row in zip(result.symbols, result.matrix, strict=True)
    ]
    return safe_csv_response("correlation_matrix.csv", headers, rows)


# ---- F13: zero-side-effect watchlist daily digest preview ----


def build_watchlist_digest_preview_data(
    db: Session,
    *,
    symbols: list[int] | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    """Read-only aggregation of resonance, snapshot diffs and last quality audit."""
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
        empty = build_watchlist_digest_preview([], [], [])
        return {
            "as_of": date.today().isoformat(),
            "symbols": [],
            "resonance": [],
            "snapshot_changes": [],
            "quality_audit": empty.quality_audit,
            "markdown_summary": empty.markdown_summary,
            "notice": DIGEST_PREVIEW_NOTICE,
        }
    selected = enforce_batch_limit(ids, name="symbols", max_items=30)
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(selected)))
        .scalars()
        .all()
    }
    labels = [secs[sid].code or str(sid) for sid in selected if sid in secs]
    entries = [
        SignalMatrixInput(
            symbol=str(sid), bars=_signal_bars(db, sid), code=secs[sid].code, name=secs[sid].name
        )
        for sid in selected
        if sid in secs
    ]
    matrix = compute_signal_matrix(entries, execution_mode="stateless")
    resonance_rows = [
        {
            "symbol": row.code or row.symbol,
            "long_count": row.long_count,
            "as_of_date": row.as_of_date,
        }
        for row in matrix.items
    ]

    snapshot_diffs: list[dict[str, Any]] = []
    for sid in selected:
        if sid not in secs:
            continue
        label = secs[sid].code or str(sid)
        snaps = list(
            db.execute(
                select(SymbolAnalyticsSnapshot)
                .where(SymbolAnalyticsSnapshot.symbol == str(sid))
                .order_by(SymbolAnalyticsSnapshot.as_of_date.desc())
                .limit(2)
            )
            .scalars()
            .all()
        )
        if len(snaps) < 2:
            continue
        delta = compute_snapshot_diff(snaps[1].metrics_json or {}, snaps[0].metrics_json or {})
        score = sum(abs(float(v)) for v in delta.values() if isinstance(v, (int, float)))
        if score > 0:
            snapshot_diffs.append(
                {
                    "symbol": label,
                    "from_date": snaps[1].as_of_date.isoformat(),
                    "to_date": snaps[0].as_of_date.isoformat(),
                    "delta": delta,
                    "score": round(score, 4),
                }
            )

    audit_event = (
        db.execute(
            select(SystemRuntimeEvent)
            .where(SystemRuntimeEvent.event_type == "data_quality_audit")
            .order_by(SystemRuntimeEvent.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    quality_audit: dict[str, Any] = {
        "has_audit": False,
        "total_issues": 0,
        "by_severity": {},
        "top_issues": [],
    }
    if audit_event is not None:
        summary = dict((audit_event.payload or {}).get("summary") or {})
        issues: list[dict[str, Any]] = []
        for report in summary.get("reports") or []:
            for issue in report.get("issues") or []:
                issues.append(
                    {
                        "symbol": report.get("code") or report.get("symbol"),
                        "code": issue.get("code"),
                        "severity": issue.get("severity"),
                        "message": issue.get("message"),
                    }
                )
        quality_audit = {
            "has_audit": True,
            "total_issues": int(summary.get("total_issues") or 0),
            "by_severity": summary.get("by_severity") or {},
            "top_issues": issues[:10],
        }

    result = build_watchlist_digest_preview(labels, resonance_rows, snapshot_diffs, quality_audit)
    return {
        "as_of": date.today().isoformat(),
        "symbols": result.symbols,
        "resonance": result.resonance,
        "snapshot_changes": result.snapshot_changes,
        "quality_audit": result.quality_audit,
        "markdown_summary": result.markdown_summary,
        "notice": DIGEST_PREVIEW_NOTICE,
    }


@router.post("/research/digest/preview", response_model=DigestPreviewResponse)
def watchlist_digest_preview(
    payload: DigestPreviewRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DigestPreviewResponse:
    """Zero-side-effect daily watchlist digest preview (read-only, no notification)."""
    body = payload or DigestPreviewRequest()
    return DigestPreviewResponse(
        **build_watchlist_digest_preview_data(db, symbols=body.symbols, tag=body.tag)
    )
