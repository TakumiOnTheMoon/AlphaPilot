"""Pure-function portfolio ledger replay (Phase C / ADR-0009).

Fact source = append-only `ledger_transactions`; positions are ALWAYS derived by replaying
facts in chronological order, never stored as mutable truth.

Cost basis & accounting conventions (surfaced in API responses / UI):
- `cost_basis_method = "weighted_average"`: each BUY/RIGHTS increases total cost by
  gross + fees/taxes (fee-inclusive cost); average cost = total_cost / quantity.
- SELL releases cost at the current weighted average cost; realized PnL =
  (qty * price - sell charges) - (avg_cost * qty).
- DIVIDEND is a cash inflow net of fee/tax/other_fee; it does NOT change cost basis
  (cash dividend convention, no dividend reinvestment implied).
- SPLIT (`quantity` = bonus ratio, e.g. 0.3 means 10送3) increases shares without
  changing total cost, diluting average cost proportionally.
- RIGHTS (`quantity` = right shares, `price` = subscription price) adds shares and
  fee-inclusive subscription cost.
- FEE is an account/security-level cash expense; it does NOT capitalize into position cost.
- ADJUSTMENT is a non-cash manual correction of quantity/cost (preserves cash flow).
- REVERSAL voids the referenced transaction as a whole (including its charges) while
  keeping both rows for audit; replay skips reversed facts and reversal rows themselves.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.db.enums import TransactionType

EPS = 1e-9


class LedgerValidationError(ValueError):
    """Raised when ledger facts are internally inconsistent or invalid."""


@dataclass(frozen=True)
class LedgerEvent:
    """Immutable transaction fact consumed by the replay engine."""

    tx_type: str
    business_time: datetime = field(default_factory=lambda: datetime.now(UTC))
    id: int | None = None
    account_id: int | None = None
    security_id: int | None = None
    quantity: float | None = None
    price: float | None = None
    fee: float = 0.0
    tax: float = 0.0
    other_fee: float = 0.0
    idempotency_key: str | None = None
    reverses_tx_id: int | None = None
    note: str | None = None
    reason: str | None = None


@dataclass
class PositionState:
    """Derived state for one security (never persisted as truth)."""

    security_id: int
    quantity: float = 0.0
    total_cost: float = 0.0
    realized_pnl: float = 0.0
    cash_flow: float = 0.0
    dividends: float = 0.0
    fees: float = 0.0
    adjustments: float = 0.0

    @property
    def avg_cost(self) -> float:
        return self.total_cost / self.quantity if self.quantity > EPS else 0.0


@dataclass
class PortfolioState:
    """Derived portfolio state across all replayed transactions."""

    positions: dict[int, PositionState] = field(default_factory=dict)
    realized_pnl: float = 0.0
    cash_flow: float = 0.0
    dividends: float = 0.0
    fees: float = 0.0
    adjustments: float = 0.0
    invested_cost: float = 0.0
    transaction_count: int = 0
    active_transaction_count: int = 0

    @property
    def total_cost(self) -> float:
        return sum(p.total_cost for p in self.active_positions())

    def active_positions(self) -> list[PositionState]:
        return [p for p in self.positions.values() if p.quantity > EPS]


def _num(value: float | None, default: float = 0.0, *, name: str = "数值") -> float:
    if value is None:
        return default
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise LedgerValidationError(f"{name}不是有效数字") from exc
    if not math.isfinite(result):
        raise LedgerValidationError(f"{name}不是有限数字")
    return result


def _charges(event: LedgerEvent) -> float:
    return (
        _num(event.fee, name="手续费")
        + _num(event.tax, name="税费")
        + _num(event.other_fee, name="其他费用")
    )


def _position(state: PortfolioState, event: LedgerEvent) -> PositionState:
    if event.security_id is None:
        raise LedgerValidationError(f"{event.tx_type} 流水必须指定 security_id")
    sid = int(event.security_id)
    if sid not in state.positions:
        state.positions[sid] = PositionState(security_id=sid)
    return state.positions[sid]


def _normalize_time(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def replay_transactions(events: Iterable[LedgerEvent]) -> PortfolioState:
    """Replay append-only ledger facts into derived positions & cash flow summaries.

    Deterministic ordering: `(business_time, id)`; for DB-free events without ids,
    input order is preserved for equal timestamps (stable sort).
    """
    ordered = sorted(events, key=lambda e: (_normalize_time(e.business_time), e.id or 0))
    state = PortfolioState(transaction_count=len(ordered))

    # A reversal cancels the original fact (including charges) while both rows remain auditable.
    reversed_ids = {
        e.reverses_tx_id
        for e in ordered
        if e.tx_type == TransactionType.REVERSAL and e.reverses_tx_id is not None
    }

    for event in ordered:
        if event.tx_type == TransactionType.REVERSAL:
            continue
        if event.id is not None and event.id in reversed_ids:
            continue

        state.active_transaction_count += 1
        charges = _charges(event)

        if event.tx_type == TransactionType.BUY:
            pos = _position(state, event)
            qty = _num(event.quantity, name="买入数量")
            price = _num(event.price, name="买入价格")
            if qty <= EPS or price <= EPS:
                raise LedgerValidationError("买入数量与价格必须大于 0")
            cost = qty * price + charges
            pos.quantity += qty
            pos.total_cost += cost
            pos.cash_flow -= cost
            pos.fees += charges
            state.cash_flow -= cost
            state.fees += charges
            state.invested_cost += cost

        elif event.tx_type == TransactionType.SELL:
            pos = _position(state, event)
            qty = _num(event.quantity, name="卖出数量")
            price = _num(event.price, name="卖出价格")
            if qty <= EPS or price <= EPS:
                raise LedgerValidationError("卖出数量与价格必须大于 0")
            if qty > pos.quantity + EPS:
                raise LedgerValidationError("卖出数量超过当前持仓")
            proceeds = qty * price - charges
            released_cost = pos.avg_cost * qty
            realized = proceeds - released_cost
            pos.realized_pnl += realized
            pos.total_cost -= released_cost
            pos.quantity = max(0.0, pos.quantity - qty)
            if pos.quantity <= EPS:
                pos.quantity = 0.0
                pos.total_cost = 0.0
            pos.cash_flow += proceeds
            pos.fees += charges
            state.realized_pnl += realized
            state.cash_flow += proceeds
            state.fees += charges

        elif event.tx_type == TransactionType.DIVIDEND:
            pos = _position(state, event)
            qty = _num(event.quantity, name="分红股数")
            price = _num(event.price, name="每股分红")
            if qty <= EPS or price < -EPS:
                raise LedgerValidationError("分红股数必须大于 0，每股分红不能为负")
            net = qty * price - charges
            pos.cash_flow += net
            pos.dividends += net
            pos.fees += charges
            state.cash_flow += net
            state.dividends += net
            state.fees += charges

        elif event.tx_type == TransactionType.SPLIT:
            pos = _position(state, event)
            ratio = _num(event.quantity, name="送转比例")
            if ratio <= EPS:
                raise LedgerValidationError("送转比例必须大于 0")
            if pos.quantity > EPS:
                pos.quantity += pos.quantity * ratio
            # total_cost unchanged -> avg_cost diluted by new quantity

        elif event.tx_type == TransactionType.RIGHTS:
            pos = _position(state, event)
            qty = _num(event.quantity, name="配股数量")
            price = _num(event.price, name="配股价格")
            if qty <= EPS or price <= EPS:
                raise LedgerValidationError("配股数量与价格必须大于 0")
            cost = qty * price + charges
            pos.quantity += qty
            pos.total_cost += cost
            pos.cash_flow -= cost
            pos.fees += charges
            state.cash_flow -= cost
            state.fees += charges
            state.invested_cost += cost

        elif event.tx_type == TransactionType.FEE:
            if charges <= EPS:
                raise LedgerValidationError("费用流水必须填写手续费/税费/其他费用")
            state.cash_flow -= charges
            state.fees += charges
            if event.security_id is not None:
                pos = _position(state, event)
                pos.cash_flow -= charges
                pos.fees += charges

        elif event.tx_type == TransactionType.ADJUSTMENT:
            pos = _position(state, event)
            delta_qty = _num(event.quantity, 0.0, name="调整股数")
            delta_price = _num(event.price, 0.0, name="调整单价")
            delta_cost = delta_qty * delta_price + charges
            new_qty = pos.quantity + delta_qty
            if new_qty < -EPS:
                raise LedgerValidationError("手工调整导致持仓股数为负")
            if new_qty <= EPS:
                new_qty = 0.0
                pos.total_cost = 0.0
            else:
                pos.total_cost = max(0.0, pos.total_cost + delta_cost)
            pos.quantity = new_qty
            pos.adjustments += delta_cost
            state.adjustments += delta_cost

        else:
            raise LedgerValidationError(f"不支持的流水类型: {event.tx_type}")

    return state
