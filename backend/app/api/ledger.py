"""Phase C ledger API: accounts, append-only transactions, audit reversals and derived positions.

Single-user local mode (no auth). Mock market prices only (data_source="mock").
No broker integration, no DELETE endpoint for ledger facts (ADR-0009 / R1 / R2).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger_schemas import (
    AccountCreate,
    AccountOut,
    PortfolioPositionsResponse,
    PortfolioSummaryOut,
    PositionOut,
    TransactionCreate,
    TransactionListResponse,
    TransactionOut,
)
from app.db.enums import TransactionType
from app.db.models import Account, LedgerTransaction, MarketBar, SecurityMaster
from app.domain.ledger import EPS, LedgerEvent, LedgerValidationError, replay_transactions

router = APIRouter(tags=["ledger"])
MOCK_DATA_SOURCE = "mock"
COST_BASIS_METHOD = "weighted_average"
COST_BASIS_NOTE = (
    "加权平均成本法；买入/配股成本含手续费与税费，卖出按当期加权平均成本结转，"
    "分红为净现金流且不调整成本，送转股按送转比例稀释成本，手工调整为非现金修正。"
)
VALUATION_NOTE = (
    "估值基于 MockMarketDataProvider 最新未复权收盘价（Mock Data），非真实行情；"
    "本账本仅作手工记录与辅助分析，不构成投资建议。"
)


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _account_out(acc: Account) -> AccountOut:
    return AccountOut(
        id=acc.id,
        name=acc.name,
        currency=acc.currency,
        benchmark_note=acc.benchmark_note,
        is_default=acc.is_default,
        created_at=acc.created_at,
    )


def _default_account(db: Session) -> Account:
    acc = db.execute(select(Account).where(Account.is_default.is_(True))).scalars().first()
    if acc is None:
        acc = db.execute(select(Account).order_by(Account.id)).scalars().first()
    if acc is None:
        acc = Account(name="默认账户", currency="CNY", is_default=True)
        db.add(acc)
        db.flush()
    return acc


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


def _tx_out(tx: LedgerTransaction, reversed_ids: set[int]) -> TransactionOut:
    return TransactionOut(
        id=tx.id,
        account_id=tx.account_id,
        security_id=tx.security_id,
        tx_type=tx.tx_type,
        quantity=tx.quantity,
        price=tx.price,
        fee=tx.fee,
        tax=tx.tax,
        other_fee=tx.other_fee,
        business_time=tx.business_time,
        captured_at=tx.captured_at,
        idempotency_key=tx.idempotency_key,
        reverses_tx_id=tx.reverses_tx_id,
        note=tx.note,
        reason=tx.reason,
        is_reversed=tx.id in reversed_ids,
    )


def _normalize_time(value: datetime | None) -> datetime:
    now = datetime.now(UTC)
    if value is None:
        return now
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _validate_payload(payload: TransactionCreate) -> None:
    if payload.tx_type == TransactionType.REVERSAL:
        raise _error(422, "validation_error", "REVERSAL 只能通过冲正接口生成")
    for name in ("fee", "tax", "other_fee"):
        if getattr(payload, name) < 0:
            raise _error(422, "validation_error", f"{name} 不能为负")
    charges = payload.fee + payload.tax + payload.other_fee
    qty = payload.quantity
    price = payload.price
    t = payload.tx_type
    if t in (TransactionType.BUY, TransactionType.SELL, TransactionType.RIGHTS):
        if payload.security_id is None or qty is None or qty <= 0 or price is None or price <= 0:
            raise _error(422, "validation_error", f"{t.value} 需要 security_id、数量>0、价格>0")
    elif t == TransactionType.DIVIDEND:
        if payload.security_id is None or qty is None or qty <= 0 or price is None or price < 0:
            raise _error(422, "validation_error", "DIVIDEND 需要 security_id、股数>0、每股分红>=0")
    elif t == TransactionType.SPLIT:
        if payload.security_id is None or qty is None or qty <= 0:
            raise _error(422, "validation_error", "SPLIT 需要 security_id 与送转比例>0")
        if price not in (None, 0):
            raise _error(422, "validation_error", "SPLIT 不使用价格字段")
    elif t == TransactionType.FEE:
        if charges <= 0:
            raise _error(422, "validation_error", "FEE 需要填写手续费/税费/其他费用")
    elif t == TransactionType.ADJUSTMENT:
        if payload.security_id is None or (qty is None or abs(qty) <= EPS) and charges <= EPS:
            raise _error(
                422, "validation_error", "ADJUSTMENT 需要 security_id 及非零数量调整或费用调整"
            )


# ---------- accounts ----------


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[AccountOut]:
    accounts = db.execute(select(Account).order_by(Account.id)).scalars().all()
    return [_account_out(a) for a in accounts]


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(
    payload: AccountCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AccountOut:
    existing = db.execute(select(Account).where(Account.name == payload.name)).scalars().first()
    if existing is not None:
        raise _error(409, "duplicate_account", f"账户名称已存在: {payload.name}")
    acc = Account(
        name=payload.name,
        currency=payload.currency,
        benchmark_note=payload.benchmark_note,
        is_default=payload.is_default,
    )
    if payload.is_default:
        for other in (
            db.execute(select(Account).where(Account.is_default.is_(True))).scalars().all()
        ):
            other.is_default = False
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return _account_out(acc)


# ---------- append-only ledger transactions ----------


@router.get("/ledger/transactions", response_model=TransactionListResponse)
def list_transactions(
    account_id: int | None = Query(default=None),
    security_id: int | None = Query(default=None),
    tx_type: TransactionType | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> TransactionListResponse:
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    if security_id is not None:
        stmt = stmt.where(LedgerTransaction.security_id == security_id)
    if tx_type is not None:
        stmt = stmt.where(LedgerTransaction.tx_type == tx_type.value)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = (
        db.execute(
            stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id)
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    reversed_ids = _reversed_ids(db)
    return TransactionListResponse(
        items=[_tx_out(tx, reversed_ids) for tx in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/ledger/transactions", status_code=201)
def create_transaction(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> JSONResponse:
    _validate_payload(payload)
    acc = db.get(Account, payload.account_id)
    if acc is None:
        raise _error(404, "not_found", f"account {payload.account_id} not found")
    if payload.security_id is not None and db.get(SecurityMaster, payload.security_id) is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")

    idem_key = payload.idempotency_key or str(uuid4())
    existing = (
        db.execute(select(LedgerTransaction).where(LedgerTransaction.idempotency_key == idem_key))
        .scalars()
        .first()
    )
    if existing is not None:
        # Idempotent replay: return the original fact instead of creating a duplicate.
        return JSONResponse(
            status_code=200,
            content=_tx_out(existing, _reversed_ids(db)).model_dump(mode="json"),
        )

    tx = LedgerTransaction(
        account_id=acc.id,
        security_id=payload.security_id,
        tx_type=payload.tx_type.value,
        quantity=payload.quantity,
        price=payload.price,
        fee=payload.fee,
        tax=payload.tax,
        other_fee=payload.other_fee,
        business_time=_normalize_time(payload.business_time),
        idempotency_key=idem_key,
        note=payload.note,
        reason=payload.reason,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return JSONResponse(
        status_code=201,
        content=_tx_out(tx, _reversed_ids(db)).model_dump(mode="json"),
    )


@router.post("/ledger/transactions/{tx_id}/reverse", status_code=201)
def reverse_transaction(
    tx_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> JSONResponse:
    """Audit reversal: append a REVERSAL fact; never physically delete the original."""
    original = db.get(LedgerTransaction, tx_id)
    if original is None:
        raise _error(404, "not_found", f"transaction {tx_id} not found")
    if original.tx_type == TransactionType.REVERSAL:
        raise _error(409, "invalid_reversal", "冲正流水本身不可再次冲正")
    existing = (
        db.execute(select(LedgerTransaction).where(LedgerTransaction.reverses_tx_id == tx_id))
        .scalars()
        .first()
    )
    if existing is not None:
        raise _error(409, "already_reversed", f"流水 {tx_id} 已被冲正")

    reversal = LedgerTransaction(
        account_id=original.account_id,
        security_id=original.security_id,
        tx_type=TransactionType.REVERSAL.value,
        quantity=original.quantity,
        price=original.price,
        fee=original.fee,
        tax=original.tax,
        other_fee=original.other_fee,
        business_time=datetime.now(UTC),
        idempotency_key=f"reversal:{tx_id}",
        reverses_tx_id=original.id,
        note=original.note,
        reason=f"审计冲正原流水 #{tx_id}",
    )
    db.add(reversal)
    db.commit()
    db.refresh(reversal)
    return JSONResponse(
        status_code=201,
        content=_tx_out(reversal, _reversed_ids(db)).model_dump(mode="json"),
    )


# ---------- derived positions (replayed from facts, never stored as truth) ----------


def _to_event(tx: LedgerTransaction) -> LedgerEvent:
    return LedgerEvent(
        id=tx.id,
        account_id=tx.account_id,
        security_id=tx.security_id,
        tx_type=tx.tx_type,
        quantity=tx.quantity,
        price=tx.price,
        fee=tx.fee,
        tax=tx.tax,
        other_fee=tx.other_fee,
        business_time=tx.business_time,
        idempotency_key=tx.idempotency_key,
        reverses_tx_id=tx.reverses_tx_id,
        note=tx.note,
        reason=tx.reason,
    )


def _latest_bar(db: Session, security_id: int) -> MarketBar | None:
    return (
        db.execute(
            select(MarketBar)
            .where(
                MarketBar.security_id == security_id,
                MarketBar.adjust_type == "none",
                MarketBar.is_conflict.is_(False),
            )
            .order_by(MarketBar.trade_date.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def _money(value: float) -> float:
    return round(value, 2)


@router.get("/portfolio/positions", response_model=PortfolioPositionsResponse)
def derived_positions(
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioPositionsResponse:
    if account_id is not None and db.get(Account, account_id) is None:
        raise _error(404, "not_found", f"account {account_id} not found")
    stmt = select(LedgerTransaction)
    if account_id is not None:
        stmt = stmt.where(LedgerTransaction.account_id == account_id)
    txs = (
        db.execute(stmt.order_by(LedgerTransaction.business_time, LedgerTransaction.id))
        .scalars()
        .all()
    )
    try:
        state = replay_transactions(_to_event(tx) for tx in txs)
    except LedgerValidationError as exc:
        raise _error(422, "ledger_invalid", str(exc)) from exc

    positions: list[PositionOut] = []
    total_market_value = 0.0
    total_unrealized = 0.0
    valuation_available = True
    for pos in state.active_positions():
        sec = db.get(SecurityMaster, pos.security_id)
        if sec is None:
            continue
        bar = _latest_bar(db, pos.security_id)
        latest_close = bar.close if bar is not None else None
        market_value = pos.quantity * latest_close if latest_close is not None else None
        unrealized = market_value - pos.total_cost if market_value is not None else None
        unrealized_pct = (
            unrealized / pos.total_cost * 100
            if unrealized is not None and pos.total_cost > EPS
            else None
        )
        if market_value is not None:
            total_market_value += market_value
            assert unrealized is not None
            total_unrealized += unrealized
        else:
            valuation_available = False
        positions.append(
            PositionOut(
                security_id=sec.security_id,
                code=sec.code,
                exchange=sec.exchange,
                name=sec.name,
                industry=sec.industry,
                quantity=round(pos.quantity, 4),
                avg_cost=round(pos.avg_cost, 4),
                total_cost=_money(pos.total_cost),
                latest_close=latest_close,
                latest_trade_date=bar.trade_date if bar else None,
                market_value=_money(market_value) if market_value is not None else None,
                unrealized_pnl=_money(unrealized) if unrealized is not None else None,
                unrealized_pnl_pct=round(unrealized_pct, 2) if unrealized_pct is not None else None,
                realized_pnl=_money(pos.realized_pnl),
                cash_flow=_money(pos.cash_flow),
                dividends=_money(pos.dividends),
                fees=_money(pos.fees),
                quality_status=bar.quality_status if bar else None,
            )
        )

    return PortfolioPositionsResponse(
        data_source=MOCK_DATA_SOURCE,
        cost_basis_method=COST_BASIS_METHOD,
        fee_inclusive_cost=True,
        cost_basis_note=COST_BASIS_NOTE,
        valuation_note=VALUATION_NOTE,
        summary=PortfolioSummaryOut(
            total_market_value=_money(total_market_value),
            total_cost=_money(state.total_cost),
            realized_pnl=_money(state.realized_pnl),
            unrealized_pnl=_money(total_unrealized) if valuation_available else None,
            cash_flow=_money(state.cash_flow),
            dividends=_money(state.dividends),
            fees=_money(state.fees),
            position_count=len(positions),
            transaction_count=state.transaction_count,
            active_transaction_count=state.active_transaction_count,
        ),
        positions=positions,
    )
