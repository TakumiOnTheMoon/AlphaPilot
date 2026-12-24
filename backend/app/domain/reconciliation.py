"""Phase P: pure-function portfolio reconciliation (ledger arithmetic identity check).

The reconciliation verifies the accounting identity derived from the append-only ledger:

    realized_pnl + dividends + unrealized_pnl  ==  cash + market_value

(BUY/RIGHTS fees are capitalized into the fee-inclusive cost basis, so fees are already
reflected inside realized/unrealized PnL and are reported separately only as an
informational figure.) Both sides come from the replayed facts; ``difference`` is the
left-hand minus right-hand residual (normally 0 up to rounding). ``is_balanced`` requires
|difference| <= tolerance (default 0.01, one cent rounding). No I/O, no DB; surfaced via
``GET /api/v1/portfolio/reconciliation-report``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

EPS = 1e-9

RECONCILIATION_NOTE = (
    "账本对账：由账本流水重放派生现金(cash_flow)、持仓、已实现/未实现盈亏与分红，"
    "校验会计恒等式「已实现盈亏 + 分红 + 未实现盈亏 == 现金 + 持仓市值」"
    "（买入费用已含进成本法，费用仅作展示）；"
    "difference = 左侧 - 右侧，|difference| ≤ 容差(默认 0.01) 时判定为已平账。"
    "若存在未估值持仓（无可用收盘价）则以成本计入并在 unvalued_positions 标注。"
)


@dataclass(frozen=True)
class ReconciliationPosition:
    security_id: int
    code: str
    name: str
    quantity: float
    avg_cost: float
    total_cost: float
    latest_close: float | None
    market_value: float | None
    unrealized_pnl: float | None


@dataclass
class ReconciliationReport:
    period_start: date | None = None
    period_end: date | None = None
    cash: float = 0.0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = None
    dividends: float = 0.0
    fees: float = 0.0
    invested_cost: float = 0.0
    left_side: float = 0.0  # realized + dividends + unrealized
    right_side: float = 0.0  # cash + market value
    difference: float = 0.0
    tolerance: float = 0.01
    is_balanced: bool = True
    unvalued_positions: list[str] = field(default_factory=list)
    positions: list[ReconciliationPosition] = field(default_factory=list)
    transaction_count: int = 0
    active_transaction_count: int = 0


def compute_reconciliation(
    *,
    positions: list[ReconciliationPosition],
    cash: float,
    realized_pnl: float,
    dividends: float,
    fees: float,
    total_cost: float,
    invested_cost: float = 0.0,
    transaction_count: int = 0,
    active_transaction_count: int = 0,
    opened_at: datetime | None = None,
    closed_at: date | None = None,
    tolerance: float = 0.01,
) -> ReconciliationReport:
    """Verify ``realized + dividends - fees + unrealized == cash + market_value``."""
    total_mv = 0.0
    unvalued: list[str] = []
    unrealized_total = 0.0
    unrealized_known = True
    for p in positions:
        if p.market_value is not None:
            total_mv += p.market_value
            if p.unrealized_pnl is not None:
                unrealized_total += p.unrealized_pnl
        else:
            unvalued.append(f"{p.code} {p.name}".strip())
            unrealized_known = False
            # Conservative: value the position at its cost basis => unrealized contribution 0.
            total_mv += p.total_cost

    left = realized_pnl + dividends + unrealized_total
    right = cash + total_mv
    difference = round(left - right, 2)

    return ReconciliationReport(
        period_start=opened_at.date() if opened_at is not None else None,
        period_end=closed_at,
        cash=round(cash, 2),
        total_market_value=round(total_mv, 2),
        total_cost=round(total_cost, 2),
        realized_pnl=round(realized_pnl, 2),
        unrealized_pnl=round(unrealized_total, 2) if unrealized_known else None,
        dividends=round(dividends, 2),
        fees=round(fees, 2),
        invested_cost=round(invested_cost, 2),
        left_side=round(left, 2),
        right_side=round(right, 2),
        difference=difference,
        tolerance=tolerance,
        is_balanced=abs(difference) <= tolerance + EPS,
        unvalued_positions=unvalued,
        positions=positions,
        transaction_count=transaction_count,
        active_transaction_count=active_transaction_count,
    )
