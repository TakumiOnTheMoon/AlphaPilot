"""Phase U Stage 5: authenticated safe CSV export endpoints (ledger/watchlist/backtest)."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.research import _summary
from app.db.enums import TransactionType
from app.db.models import (
    Account,
    BacktestRun,
    LedgerTransaction,
    SecurityMaster,
    Watchlist,
    WatchlistItem,
)
from app.domain.export import render_csv

router = APIRouter(tags=["export"])

MAX_EXPORT_ROWS = 10000


def _iso(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.isoformat()


def _csv_response(filename: str, content: str) -> Response:
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


def _reversed_ids(db: Session) -> set[int]:
    rows = (
        db.execute(
            select(LedgerTransaction.reverses_tx_id).where(
                LedgerTransaction.tx_type == TransactionType.REVERSAL,
                LedgerTransaction.reverses_tx_id.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    return {int(v) for v in rows if v is not None}


@router.get("/export/ledger.csv")
def export_ledger_csv(
    account_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export append-only ledger transactions (read-only, CSV formula-safe)."""
    stmt = (
        select(LedgerTransaction, Account.name, SecurityMaster.code, SecurityMaster.name)
        .join(Account, LedgerTransaction.account_id == Account.id)
        .outerjoin(SecurityMaster, LedgerTransaction.security_id == SecurityMaster.security_id)
        .order_by(LedgerTransaction.business_time, LedgerTransaction.id)
    )
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    rows = db.execute(stmt.limit(MAX_EXPORT_ROWS)).all()
    reversed_ids = _reversed_ids(db)
    headers = [
        "id",
        "account_id",
        "account_name",
        "security_id",
        "code",
        "name",
        "tx_type",
        "quantity",
        "price",
        "fee",
        "tax",
        "other_fee",
        "business_time",
        "captured_at",
        "idempotency_key",
        "source",
        "external_ref",
        "reverses_tx_id",
        "is_reversed",
        "note",
        "reason",
    ]
    data: list[dict[str, object]] = []
    for tx, account_name, code, sec_name in rows:
        data.append(
            {
                "id": tx.id,
                "account_id": tx.account_id,
                "account_name": account_name,
                "security_id": tx.security_id,
                "code": code,
                "name": sec_name,
                "tx_type": tx.tx_type,
                "quantity": tx.quantity,
                "price": tx.price,
                "fee": tx.fee,
                "tax": tx.tax,
                "other_fee": tx.other_fee,
                "business_time": _iso(tx.business_time),
                "captured_at": _iso(tx.captured_at),
                "idempotency_key": tx.idempotency_key,
                "source": getattr(tx, "source", "manual"),
                "external_ref": getattr(tx, "external_ref", None),
                "reverses_tx_id": tx.reverses_tx_id,
                "is_reversed": tx.id in reversed_ids,
                "note": tx.note,
                "reason": tx.reason,
            }
        )
    return _csv_response("ledger.csv", render_csv(headers, data))


@router.get("/export/watchlist.csv")
def export_watchlist_csv(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export watchlist items with tags/notes and stored-market summary."""
    stmt = (
        select(WatchlistItem, Watchlist.name, SecurityMaster)
        .join(Watchlist, WatchlistItem.watchlist_id == Watchlist.id)
        .join(SecurityMaster, WatchlistItem.security_id == SecurityMaster.security_id)
        .order_by(Watchlist.id, WatchlistItem.sort_order, WatchlistItem.id)
        .limit(MAX_EXPORT_ROWS)
    )
    headers = [
        "item_id",
        "watchlist_id",
        "watchlist_name",
        "security_id",
        "code",
        "exchange",
        "name",
        "industry",
        "latest_close",
        "change_pct",
        "quality_status",
        "tags",
        "note",
        "sort_order",
        "added_at",
    ]
    data: list[dict[str, object]] = []
    for item, wl_name, sec in db.execute(stmt).all():
        summary = _summary(sec, db)
        data.append(
            {
                "item_id": item.id,
                "watchlist_id": item.watchlist_id,
                "watchlist_name": wl_name,
                "security_id": sec.security_id,
                "code": sec.code,
                "exchange": sec.exchange,
                "name": sec.name,
                "industry": sec.industry,
                "latest_close": summary.latest_close,
                "change_pct": summary.change_pct,
                "quality_status": summary.quality_status,
                "tags": "|".join(str(t) for t in (item.tags_json or [])),
                "note": item.note,
                "sort_order": item.sort_order,
                "added_at": _iso(item.added_at),
            }
        )
    return _csv_response("watchlist.csv", render_csv(headers, data))


@router.get("/export/backtest/{run_id}.csv")
def export_backtest_csv(
    run_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export one saved backtest run's equity curve and simulated trades as CSV."""
    pair = db.execute(
        select(BacktestRun, SecurityMaster)
        .join(SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id)
        .where(BacktestRun.id == run_id)
    ).first()
    if pair is None:
        raise HTTPException(
            status_code=404,
            detail={"error": {"code": "not_found", "message": f"backtest run {run_id} not found"}},
        )
    run, sec = pair
    headers = [
        "run_id",
        "code",
        "name",
        "strategy_name",
        "row_type",
        "date",
        "equity",
        "value",
        "cash",
        "position",
        "close",
        "side",
        "signal_date",
        "fill_date",
        "fill_price",
        "quantity",
        "gross",
        "fee",
        "slippage_cost",
        "commission",
        "stamp_tax",
        "transfer_fee",
        "realized_pnl",
        "cash_after",
        "params_json",
    ]
    params_json = json.dumps(run.params or {}, ensure_ascii=False, sort_keys=True)
    rows: list[dict[str, object]] = []
    for point in run.equity_curve or []:
        rows.append(
            {
                "run_id": run.id,
                "code": sec.code,
                "name": sec.name,
                "strategy_name": run.strategy_name,
                "row_type": "equity",
                "date": point.get("date"),
                "equity": point.get("equity"),
                "value": point.get("value"),
                "cash": point.get("cash"),
                "position": point.get("position"),
                "close": point.get("close"),
                "params_json": params_json,
            }
        )
    for trade in run.trades or []:
        rows.append(
            {
                "run_id": run.id,
                "code": sec.code,
                "name": sec.name,
                "strategy_name": run.strategy_name,
                "row_type": "trade",
                "date": trade.get("fill_date"),
                "side": trade.get("side"),
                "signal_date": trade.get("signal_date"),
                "fill_date": trade.get("fill_date"),
                "fill_price": trade.get("fill_price"),
                "quantity": trade.get("quantity"),
                "gross": trade.get("gross"),
                "fee": trade.get("fee"),
                "slippage_cost": trade.get("slippage_cost"),
                "commission": trade.get("commission"),
                "stamp_tax": trade.get("stamp_tax"),
                "transfer_fee": trade.get("transfer_fee"),
                "realized_pnl": trade.get("realized_pnl"),
                "cash_after": trade.get("cash_after"),
                "params_json": params_json,
            }
        )
    return _csv_response(f"backtest_{run_id}.csv", render_csv(headers, rows))
