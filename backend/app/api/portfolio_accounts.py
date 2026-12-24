"""Phase Q: multi-account ledger management + aggregated summary API.

- ``GET  /api/v1/portfolio/accounts`` — list every account with derived net value, cash,
  position count and return (from ledger replay + accepted closes; Mock valuation).
- ``POST /api/v1/portfolio/accounts`` — create an account (name unique, broker label, note).
- ``GET  /api/v1/portfolio/summary``  — ``account_id=ALL`` aggregates every account;
  a numeric ``account_id`` (or omitted → default account) returns a single account view.

Accounts are bookkeeping metadata only — no broker credentials, no trading (R1/R2/R5).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.ledger import _latest_bar, _to_event
from app.db.models import Account, LedgerTransaction, PortfolioAccount, SecurityMaster
from app.domain.ledger import LedgerValidationError, replay_transactions
from app.domain.portfolio_accounts import (
    SUMMARY_NOTE,
    AccountSummary,
    account_summary,
    aggregate_account_summaries,
)

router = APIRouter(tags=["portfolio"])

MOCK_DATA_SOURCE = "mock"
COST_BASIS_METHOD = "weighted_average"
ALL_ACCOUNTS = "ALL"


class PortfolioAccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    broker_label: str | None = Field(default=None, max_length=128)
    currency: str = Field(default="CNY", max_length=8)
    is_default: bool = False
    note: str | None = None


class PortfolioAccountOut(BaseModel):
    id: int
    name: str
    broker_label: str | None = None
    currency: str
    is_default: bool
    note: str | None = None
    ledger_account_id: int | None = None
    position_count: int = 0
    transaction_count: int = 0
    total_market_value: float = 0.0
    cash: float = 0.0
    net_value: float = 0.0
    total_return: float = 0.0
    total_return_pct: float | None = None
    position_ratio_pct: float | None = None
    valuation_complete: bool = True
    ledger_valid: bool = True


class PortfolioAccountsResponse(BaseModel):
    data_source: str = MOCK_DATA_SOURCE
    note: str = SUMMARY_NOTE
    count: int = 0
    total_net_value: float = 0.0
    accounts: list[PortfolioAccountOut] = []


class PortfolioSummaryResponse(BaseModel):
    data_source: str = MOCK_DATA_SOURCE
    cost_basis_method: str = COST_BASIS_METHOD
    note: str = SUMMARY_NOTE
    scope: str = "single"  # single | ALL
    account_id: int | None = None
    account_count: int = 0
    position_count: int = 0
    transaction_count: int = 0
    active_transaction_count: int = 0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    cash: float = 0.0
    net_value: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = None
    dividends: float = 0.0
    fees: float = 0.0
    total_return: float = 0.0
    total_return_pct: float | None = None
    position_ratio_pct: float | None = None
    valuation_complete: bool = True
    ledger_valid: bool = True
    accounts: list[PortfolioAccountOut] = []


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _registry_rows(db: Session) -> list[PortfolioAccount]:
    return list(db.execute(select(PortfolioAccount).order_by(PortfolioAccount.id)).scalars().all())


def _ledger_account_for(db: Session, registry: PortfolioAccount) -> Account:
    """Map a registry row onto its ledger ``accounts`` row (by name; else default account)."""
    acc = db.execute(select(Account).where(Account.name == registry.name)).scalars().first()
    if acc is not None:
        return acc
    default = db.execute(select(Account).where(Account.is_default.is_(True))).scalars().first()
    if default is None:
        default = db.execute(select(Account).order_by(Account.id)).scalars().first()
    if default is None:
        default = Account(name="默认账户", currency="CNY", is_default=True)
        db.add(default)
        db.flush()
    return default


def _sync_registry(db: Session) -> list[PortfolioAccount]:
    """Ensure every ledger account has a registry row (mirrors the ``0013`` backfill)."""
    rows = _registry_rows(db)
    known = {r.name for r in rows}
    ledger_accounts = db.execute(select(Account).order_by(Account.id)).scalars().all()
    created = False
    for acc in ledger_accounts:
        if acc.name in known:
            continue
        db.add(
            PortfolioAccount(
                name=acc.name,
                broker_label=None,
                currency=acc.currency,
                is_default=acc.is_default,
                note=acc.benchmark_note,
            )
        )
        created = True
    if created:
        db.commit()
        rows = _registry_rows(db)
    return rows


def _account_events(db: Session, ledger_account_id: int) -> list:
    txs = (
        db.execute(
            select(LedgerTransaction)
            .where(LedgerTransaction.account_id == ledger_account_id)
            .order_by(LedgerTransaction.business_time, LedgerTransaction.id)
        )
        .scalars()
        .all()
    )
    return [_to_event(tx) for tx in txs]


def _derive_summary(
    db: Session, registry: PortfolioAccount, *, strict: bool = True
) -> AccountSummary:
    """Replay one account's ledger facts and derive its summary metrics.

    ``strict=False`` is used for list/ALL views so one account with an inconsistent
    ledger cannot break the whole account switcher; it is surfaced as ``ledger_valid=False``.
    """
    ledger_acc = _ledger_account_for(db, registry)
    events = _account_events(db, ledger_acc.id)
    try:
        state = replay_transactions(events)
    except LedgerValidationError as exc:
        if strict:
            raise _error(422, "ledger_invalid", str(exc)) from exc
        return account_summary(
            account_id=registry.id,
            name=registry.name,
            currency=registry.currency,
            broker_label=registry.broker_label,
            is_default=registry.is_default,
            note=registry.note,
            valuation_complete=False,
            ledger_valid=False,
        )

    total_mv = 0.0
    total_unrealized = 0.0
    valuation_ok = True
    position_count = 0
    for pos in state.active_positions():
        sec = db.get(SecurityMaster, pos.security_id)
        if sec is None:
            continue
        position_count += 1
        bar = _latest_bar(db, pos.security_id)
        if bar is None:
            valuation_ok = False
            continue
        mv = pos.quantity * bar.close
        total_mv += mv
        total_unrealized += mv - pos.total_cost

    return account_summary(
        account_id=registry.id,
        name=registry.name,
        currency=registry.currency,
        broker_label=registry.broker_label,
        is_default=registry.is_default,
        note=registry.note,
        position_count=position_count,
        transaction_count=state.transaction_count,
        active_transaction_count=state.active_transaction_count,
        total_market_value=total_mv,
        total_cost=state.total_cost,
        cash=state.cash_flow,
        realized_pnl=state.realized_pnl,
        unrealized_pnl=total_unrealized if valuation_ok else None,
        dividends=state.dividends,
        fees=state.fees,
        valuation_complete=valuation_ok,
        invested_cost=state.invested_cost,
    )


def _invested_cost(db: Session, registry: PortfolioAccount) -> float:
    """Invested cost basis of an account (denominator of the total-return percentage)."""
    ledger_acc = _ledger_account_for(db, registry)
    try:
        return replay_transactions(_account_events(db, ledger_acc.id)).invested_cost
    except LedgerValidationError:
        return 0.0


def _account_out(summary: AccountSummary, ledger_account_id: int | None) -> PortfolioAccountOut:
    return PortfolioAccountOut(
        id=summary.account_id,
        name=summary.name,
        broker_label=summary.broker_label,
        currency=summary.currency,
        is_default=summary.is_default,
        note=summary.note,
        ledger_account_id=ledger_account_id,
        position_count=summary.position_count,
        transaction_count=summary.transaction_count,
        total_market_value=summary.total_market_value,
        cash=summary.cash,
        net_value=summary.net_value,
        total_return=summary.total_return,
        total_return_pct=summary.total_return_pct,
        position_ratio_pct=summary.position_ratio_pct,
        valuation_complete=summary.valuation_complete,
        ledger_valid=summary.ledger_valid,
    )


@router.get("/portfolio/accounts", response_model=PortfolioAccountsResponse)
def list_portfolio_accounts(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioAccountsResponse:
    """List every account with derived net value / cash / position count."""
    rows = _sync_registry(db)
    out: list[PortfolioAccountOut] = []
    summaries: list[AccountSummary] = []
    for registry in rows:
        summary = _derive_summary(db, registry, strict=False)
        summaries.append(summary)
        ledger_acc = _ledger_account_for(db, registry)
        out.append(_account_out(summary, ledger_acc.id))
    # Mirror aggregate_account_summaries(): any unvalued/invalid account makes the
    # aggregate fall back to cost + cash for every account.
    if all(s.valuation_complete for s in summaries):
        total_net = sum(s.net_value for s in summaries)
    else:
        total_net = sum(s.total_cost + s.cash for s in summaries)
    return PortfolioAccountsResponse(
        count=len(out), total_net_value=round(total_net, 2), accounts=out
    )


@router.post("/portfolio/accounts", response_model=PortfolioAccountOut, status_code=201)
def create_portfolio_account(
    payload: PortfolioAccountCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioAccountOut:
    """Create an account (unique name; registry row + mirrored ledger ``accounts`` row)."""
    name = payload.name.strip()
    if not name:
        raise _error(422, "validation_error", "账户名称不能为空")
    exists = (
        db.execute(select(PortfolioAccount).where(PortfolioAccount.name == name)).scalars().first()
    )
    if exists is not None:
        raise _error(409, "duplicate_account", f"账户名称已存在: {name}")
    ledger_exists = db.execute(select(Account).where(Account.name == name)).scalars().first()
    if ledger_exists is not None:
        raise _error(409, "duplicate_account", f"账户名称已存在: {name}")
    if payload.is_default:
        for other in (
            db.execute(select(PortfolioAccount).where(PortfolioAccount.is_default.is_(True)))
            .scalars()
            .all()
        ):
            other.is_default = False
        for ledger_other in (
            db.execute(select(Account).where(Account.is_default.is_(True))).scalars().all()
        ):
            ledger_other.is_default = False
    ledger_acc = Account(
        name=name,
        currency=payload.currency,
        benchmark_note=payload.note,
        is_default=payload.is_default,
    )
    registry = PortfolioAccount(
        name=name,
        broker_label=payload.broker_label,
        currency=payload.currency,
        is_default=payload.is_default,
        note=payload.note,
    )
    db.add(ledger_acc)
    db.add(registry)
    db.commit()
    db.refresh(registry)
    db.refresh(ledger_acc)
    summary = _derive_summary(db, registry)
    return _account_out(summary, ledger_acc.id)


@router.get("/portfolio/summary", response_model=PortfolioSummaryResponse)
def portfolio_summary(
    account_id: str | None = Query(
        default=None, description="account id, or ALL to aggregate every account"
    ),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioSummaryResponse:
    """Aggregated (``ALL``) or single-account summary: net value, total return, position ratio."""
    rows = _sync_registry(db)
    if account_id is not None and account_id.strip().upper() == ALL_ACCOUNTS:
        summaries: list[AccountSummary] = []
        invested_total = 0.0
        out: list[PortfolioAccountOut] = []
        for registry in rows:
            summary = _derive_summary(db, registry, strict=False)
            summaries.append(summary)
            invested_total += _invested_cost(db, registry)
            ledger_acc = _ledger_account_for(db, registry)
            out.append(_account_out(summary, ledger_acc.id))
        agg = aggregate_account_summaries(summaries, invested_cost=invested_total)
        all_ledger_valid = all(s.ledger_valid for s in summaries)
        return PortfolioSummaryResponse(
            scope=ALL_ACCOUNTS,
            account_id=None,
            account_count=agg.account_count,
            position_count=agg.position_count,
            transaction_count=agg.transaction_count,
            active_transaction_count=agg.active_transaction_count,
            total_market_value=agg.total_market_value,
            total_cost=agg.total_cost,
            cash=agg.cash,
            net_value=agg.net_value,
            realized_pnl=agg.realized_pnl,
            unrealized_pnl=agg.unrealized_pnl,
            dividends=agg.dividends,
            fees=agg.fees,
            total_return=agg.total_return,
            total_return_pct=agg.total_return_pct,
            position_ratio_pct=agg.position_ratio_pct,
            valuation_complete=agg.valuation_complete,
            ledger_valid=all_ledger_valid,
            accounts=out,
        )

    target: PortfolioAccount | None
    if account_id is not None:
        try:
            numeric_id = int(account_id)
        except ValueError as exc:
            raise _error(422, "validation_error", "account_id 必须为数字或 ALL") from exc
        target = next((r for r in rows if r.id == numeric_id), None)
        if target is None:
            raise _error(404, "not_found", f"account {numeric_id} not found")
    else:
        target = next((r for r in rows if r.is_default), rows[0] if rows else None)
    if target is None:
        return PortfolioSummaryResponse(scope="single")
    summary = _derive_summary(db, target)
    ledger_acc = _ledger_account_for(db, target)
    return PortfolioSummaryResponse(
        scope="single",
        account_id=summary.account_id,
        account_count=1,
        position_count=summary.position_count,
        transaction_count=summary.transaction_count,
        active_transaction_count=summary.active_transaction_count,
        total_market_value=summary.total_market_value,
        total_cost=summary.total_cost,
        cash=summary.cash,
        net_value=summary.net_value,
        realized_pnl=summary.realized_pnl,
        unrealized_pnl=summary.unrealized_pnl,
        dividends=summary.dividends,
        fees=summary.fees,
        total_return=summary.total_return,
        total_return_pct=summary.total_return_pct,
        position_ratio_pct=summary.position_ratio_pct,
        valuation_complete=summary.valuation_complete,
        ledger_valid=summary.ledger_valid,
        accounts=[_account_out(summary, ledger_acc.id)],
    )
