"""Phase Q Stage 3: deterministic daily digest API (`/digest/list|{trade_date}|generate`).

The digest is assembled from data already stored in AlphaPilot (market bars, watchlist,
ledger replay, alert events), persisted in `daily_digests` (one row per trade date,
regenerated in place). It never fabricates news/financials and never writes the ledger.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _to_event
from app.core.config import get_settings
from app.db.models import (
    Account,
    AlertEvent,
    DailyDigest,
    LedgerTransaction,
    MarketBar,
    SecurityMaster,
    WatchlistItem,
)
from app.domain.daily_digest import (
    DailyDigestDraft,
    DailyDigestInput,
    DigestAlertItem,
    DigestIndex,
    DigestMover,
    DigestPortfolioSnapshot,
    DigestWatchItem,
    build_daily_digest,
)
from app.domain.ledger import EPS, LedgerValidationError, replay_transactions

router = APIRouter(tags=["digest"])


class DigestGenerateRequest(BaseModel):
    trade_date: date | None = None


class DigestSectionOut(BaseModel):
    key: str
    title: str
    lines: list[str] = Field(default_factory=list)


class DailyDigestOut(BaseModel):
    id: int
    trade_date: date
    title: str
    summary: str
    sections: list[DigestSectionOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    market_snapshot: dict[str, Any] = Field(default_factory=dict)
    portfolio_snapshot: dict[str, Any] = Field(default_factory=dict)
    alert_snapshot: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    data_source: str = "mock"
    generated_at: datetime


class DailyDigestListResponse(BaseModel):
    items: list[DailyDigestOut] = Field(default_factory=list)
    total: int = 0
    limit: int = 20
    offset: int = 0


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _row_out(row: DailyDigest) -> DailyDigestOut:
    return DailyDigestOut(
        id=row.id,
        trade_date=row.trade_date,
        title=row.title,
        summary=row.summary,
        sections=[DigestSectionOut(**s) for s in (row.sections or [])],
        warnings=list(row.warnings or []),
        market_snapshot=row.market_snapshot or {},
        portfolio_snapshot=row.portfolio_snapshot or {},
        alert_snapshot=row.alert_snapshot or {},
        evidence_refs=list(row.evidence_refs or []),
        data_source=row.data_source,
        generated_at=row.generated_at,
    )


def _bar_evidence(bar: MarketBar) -> dict[str, Any]:
    return {
        "table": "market_bars",
        "record_id": bar.id,
        "source": bar.source,
        "source_version": bar.source_version,
        "revision": bar.revision,
        "business_time": bar.business_time.isoformat() if bar.business_time else None,
        "disclosed_at": bar.disclosed_at.isoformat() if bar.disclosed_at else None,
        "captured_at": bar.captured_at.isoformat() if bar.captured_at else None,
        "quality_status": bar.quality_status,
        "field": "close",
    }


def _alert_evidence(alert: AlertEvent) -> dict[str, Any]:
    return {
        "table": "alert_events",
        "record_id": alert.id,
        "source": "alerts",
        "revision": 0,
        "disclosed_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
        "captured_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
        "quality_status": "unread" if not alert.is_read else "read",
        "field": "message",
    }


def _latest_trade_date(db: Session) -> date | None:
    return db.execute(
        select(func.max(MarketBar.trade_date)).where(
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
    ).scalar()


def _build_digest_input(db: Session, trade_date: date) -> DailyDigestInput:
    settings = get_settings()
    end_of_day = datetime.combine(trade_date, time(23, 59, 59, 999999), tzinfo=UTC)
    all_bars = (
        db.execute(
            select(MarketBar)
            .where(
                MarketBar.adjust_type == "none",
                MarketBar.trade_date <= trade_date,
                MarketBar.disclosed_at.is_not(None),
                MarketBar.disclosed_at <= end_of_day,
            )
            .order_by(MarketBar.security_id, MarketBar.trade_date, MarketBar.id)
        )
        .scalars()
        .all()
    )
    quality_alert_count = sum(1 for b in all_bars if not b.is_conflict and b.quality_status != "ok")
    conflict_count = sum(1 for b in all_bars if b.is_conflict)
    bars_by_sec: dict[int, list[MarketBar]] = {}
    for bar in all_bars:
        if bar.is_conflict:
            continue
        bars_by_sec.setdefault(int(bar.security_id), []).append(bar)
    securities = {
        int(s.security_id): s
        for s in db.execute(select(SecurityMaster).order_by(SecurityMaster.security_id))
        .scalars()
        .all()
    }
    market_trade_date = max((b.trade_date for b in all_bars), default=None)

    evidence_refs: list[dict[str, object]] = []
    seen_refs: set[tuple[str, int]] = set()

    def add_ref(ref: dict[str, Any]) -> None:
        key = (str(ref.get("table")), int(ref.get("record_id", 0)))
        if key in seen_refs or len(evidence_refs) >= 40:
            return
        seen_refs.add(key)
        evidence_refs.append(ref)

    def change_pct(bars: list[MarketBar]) -> float | None:
        if len(bars) < 2:
            return None
        prev, latest = bars[-2], bars[-1]
        if prev.close <= 0:
            return None
        return round((latest.close - prev.close) / prev.close * 100, 2)

    indices: list[DigestIndex] = []
    stock_changes: list[float] = []
    mover_candidates: list[tuple[float, str, DigestMover, MarketBar]] = []
    for security_id, bars in sorted(bars_by_sec.items()):
        sec = securities.get(security_id)
        if sec is None or not bars:
            continue
        latest = bars[-1]
        change = change_pct(bars)
        if sec.security_type == "index":
            indices.append(
                DigestIndex(
                    code=sec.code,
                    name=sec.name,
                    close=round(float(latest.close), 2),
                    change_pct=change,
                )
            )
            add_ref(_bar_evidence(latest))
        elif sec.security_type == "stock" and change is not None:
            stock_changes.append(change)
            mover = DigestMover(
                code=sec.code,
                name=sec.name,
                close=round(float(latest.close), 2),
                change_pct=change,
            )
            mover_candidates.append((abs(change), sec.code, mover, latest))

    advancers = sum(1 for c in stock_changes if c > 0)
    decliners = sum(1 for c in stock_changes if c < 0)
    flat = sum(1 for c in stock_changes if c == 0)
    mover_candidates.sort(key=lambda item: (-item[0], item[1]))
    top_movers: list[DigestMover] = []
    for _, _, mover, latest in mover_candidates[:5]:
        top_movers.append(mover)
        add_ref(_bar_evidence(latest))

    watch_items: list[DigestWatchItem] = []
    seen_watch: set[int] = set()
    watch_rows = db.execute(
        select(WatchlistItem, SecurityMaster)
        .join(SecurityMaster, WatchlistItem.security_id == SecurityMaster.security_id)
        .order_by(WatchlistItem.sort_order, WatchlistItem.id)
    ).all()
    for item, sec in watch_rows:
        if int(sec.security_id) in seen_watch:
            continue
        seen_watch.add(int(sec.security_id))
        bars = bars_by_sec.get(int(sec.security_id), [])
        watch_latest = bars[-1] if bars else None
        watch_items.append(
            DigestWatchItem(
                code=sec.code,
                name=sec.name,
                close=round(float(watch_latest.close), 2) if watch_latest else None,
                change_pct=change_pct(bars),
                note=item.note,
            )
        )
        if watch_latest is not None:
            add_ref(_bar_evidence(watch_latest))

    txs = (
        db.execute(
            select(LedgerTransaction)
            .where(LedgerTransaction.business_time <= end_of_day)
            .order_by(LedgerTransaction.business_time, LedgerTransaction.id)
        )
        .scalars()
        .all()
    )
    portfolio = DigestPortfolioSnapshot()
    if txs:
        try:
            state = replay_transactions(_to_event(tx) for tx in txs)
        except LedgerValidationError as exc:
            raise _error(422, "ledger_invalid", str(exc)) from exc
        account_count = int(db.execute(select(func.count()).select_from(Account)).scalar() or 0)
        total_mv = 0.0
        total_unrealized = 0.0
        valuation_ok = True
        position_count = 0
        for pos in state.active_positions():
            position_count += 1
            bars = bars_by_sec.get(int(pos.security_id), [])
            if not bars:
                valuation_ok = False
                continue
            latest = bars[-1]
            mv = pos.quantity * float(latest.close)
            total_mv += mv
            total_unrealized += mv - pos.total_cost
        net_value = (
            total_mv + state.cash_flow if valuation_ok else state.total_cost + state.cash_flow
        )
        total_return = (
            state.realized_pnl + state.dividends + (total_unrealized if valuation_ok else 0.0)
        )
        return_pct = (
            round(total_return / state.invested_cost * 100, 2)
            if state.invested_cost > EPS
            else None
        )
        portfolio = DigestPortfolioSnapshot(
            has_data=state.transaction_count > 0,
            account_count=account_count,
            position_count=position_count,
            net_value=round(net_value, 2),
            total_return=round(total_return, 2),
            total_return_pct=return_pct,
            cash=round(state.cash_flow, 2),
            valuation_complete=valuation_ok,
        )

    alert_rows = (
        db.execute(
            select(AlertEvent)
            .where(AlertEvent.triggered_at <= end_of_day)
            .order_by(AlertEvent.triggered_at.desc(), AlertEvent.id.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    unread_alert_count = int(
        db.execute(
            select(func.count())
            .select_from(AlertEvent)
            .where(AlertEvent.is_read.is_(False), AlertEvent.triggered_at <= end_of_day)
        ).scalar()
        or 0
    )
    for alert in alert_rows[:5]:
        add_ref(_alert_evidence(alert))

    return DailyDigestInput(
        trade_date=trade_date,
        data_source=settings.market_data_provider,
        market_trade_date=market_trade_date,
        indices=tuple(indices),
        top_movers=tuple(top_movers),
        watchlist=tuple(watch_items),
        advancers=advancers,
        decliners=decliners,
        flat=flat,
        quality_alert_count=quality_alert_count,
        conflict_count=conflict_count,
        portfolio=portfolio,
        alerts=tuple(
            DigestAlertItem(
                id=a.id,
                rule_name=a.rule_name,
                message=a.message,
                triggered_at=a.triggered_at,
                is_read=a.is_read,
            )
            for a in alert_rows
        ),
        unread_alert_count=unread_alert_count,
        evidence_refs=tuple(evidence_refs),
    )


def _apply_draft(row: DailyDigest, draft: DailyDigestDraft) -> DailyDigest:
    row.trade_date = draft.trade_date
    row.title = draft.title
    row.summary = draft.summary
    row.sections = draft.sections
    row.warnings = draft.warnings
    row.market_snapshot = draft.market_snapshot
    row.portfolio_snapshot = draft.portfolio_snapshot
    row.alert_snapshot = draft.alert_snapshot
    row.evidence_refs = draft.evidence_refs
    row.data_source = draft.data_source
    row.generated_at = draft.generated_at
    return row


@router.get("/digest/list", response_model=DailyDigestListResponse)
def list_digests(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DailyDigestListResponse:
    """Paginated digest history (newest trade date first)."""
    total = int(db.execute(select(func.count()).select_from(DailyDigest)).scalar() or 0)
    rows = (
        db.execute(
            select(DailyDigest)
            .order_by(DailyDigest.trade_date.desc(), DailyDigest.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return DailyDigestListResponse(
        items=[_row_out(row) for row in rows], total=total, limit=limit, offset=offset
    )


def generate_daily_digest(db: Session, trade_date: date | None = None) -> DailyDigest:
    """Generate (or regenerate in place) a deterministic digest for one trade date."""
    requested = trade_date
    target_date = requested or _latest_trade_date(db)
    if target_date is None:
        raise _error(422, "no_market_data", "暂无可用行情数据，无法生成每日简报")
    digest_input = _build_digest_input(db, target_date)
    if digest_input.market_trade_date is None:
        raise _error(
            422,
            "no_market_data",
            f"{target_date.isoformat()} 及之前暂无可用行情数据，无法生成每日简报",
        )
    draft = build_daily_digest(digest_input, generated_at=datetime.now(UTC))
    row = (
        db.execute(select(DailyDigest).where(DailyDigest.trade_date == target_date))
        .scalars()
        .first()
    )
    if row is None:
        row = _apply_draft(DailyDigest(), draft)
        db.add(row)
    else:
        _apply_draft(row, draft)
    db.commit()
    db.refresh(row)
    return row


@router.post("/digest/generate", response_model=DailyDigestOut)
def generate_digest(
    payload: DigestGenerateRequest | None = None,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DailyDigestOut:
    """Generate (or regenerate in place) a deterministic digest for a trade date.

    `trade_date` defaults to the latest stored market trade date; historical dates use
    only bars/ledger facts/alerts disclosed on or before that date (no look-ahead).
    """
    requested = payload.trade_date if payload is not None else None
    return _row_out(generate_daily_digest(db, requested))


@router.get("/digest/{trade_date}", response_model=DailyDigestOut)
def get_digest(
    trade_date: date,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DailyDigestOut:
    """Fetch one stored digest by trade date (404 when not generated yet)."""
    row = (
        db.execute(select(DailyDigest).where(DailyDigest.trade_date == trade_date))
        .scalars()
        .first()
    )
    if row is None:
        raise _error(404, "not_found", f"digest {trade_date.isoformat()} not found")
    return _row_out(row)
