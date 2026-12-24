"""Phase Q: pure-function multi-account ledger helpers (account summaries + aggregation).

Inputs are derived from the append-only ledger (``replay_transactions``) plus accepted
prices. No I/O, no DB; deterministic arithmetic surfaced via
``GET /api/v1/portfolio/accounts`` and ``GET /api/v1/portfolio/summary``.

Conventions:
- ``account_summary`` derives net value = market value (or cost when unvalued) + cash flow,
  total return = realized + dividends + unrealized, and the invested (position) ratio.
- ``aggregate_account_summaries`` sums every account into the ``ALL`` view: positions are
  counted per account holding (no cross-account netting, since each account is its own
  cost-basis pool).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

EPS = 1e-9

SUMMARY_NOTE = (
    "账户汇总基于账本重放派生持仓与已入库最新收盘价（Mock Data 估值口径）；"
    "净资产 = 持仓市值（未估值按成本）+ 现金流；总收益 = 已实现盈亏 + 现金分红 + 未实现盈亏；"
    "仓位比例 = 持仓市值 / (持仓市值 + 现金)。仅作辅助分析，不构成投资建议。"
)


@dataclass(frozen=True)
class AccountSummary:
    """Derived per-account net value / return / position metrics."""

    account_id: int
    name: str
    currency: str = "CNY"
    broker_label: str | None = None
    is_default: bool = False
    note: str | None = None
    position_count: int = 0
    transaction_count: int = 0
    active_transaction_count: int = 0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    cash: float = 0.0
    net_value: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = 0.0
    dividends: float = 0.0
    fees: float = 0.0
    total_return: float = 0.0
    total_return_pct: float | None = None
    position_ratio_pct: float | None = None
    valuation_complete: bool = True
    ledger_valid: bool = True


@dataclass
class AggregateSummary:
    """Combined view across every account (``account_id=ALL``)."""

    account_count: int = 0
    position_count: int = 0
    transaction_count: int = 0
    active_transaction_count: int = 0
    total_market_value: float = 0.0
    total_cost: float = 0.0
    cash: float = 0.0
    net_value: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = 0.0
    dividends: float = 0.0
    fees: float = 0.0
    total_return: float = 0.0
    total_return_pct: float | None = None
    position_ratio_pct: float | None = None
    valuation_complete: bool = True
    accounts: list[AccountSummary] = field(default_factory=list)


def _ratio_pct(numerator: float, denominator: float) -> float | None:
    if denominator <= EPS:
        return None
    return round(numerator / denominator * 100, 2)


def account_summary(
    *,
    account_id: int,
    name: str,
    currency: str = "CNY",
    broker_label: str | None = None,
    is_default: bool = False,
    note: str | None = None,
    position_count: int = 0,
    transaction_count: int = 0,
    active_transaction_count: int = 0,
    total_market_value: float = 0.0,
    total_cost: float = 0.0,
    cash: float = 0.0,
    realized_pnl: float = 0.0,
    unrealized_pnl: float | None = 0.0,
    dividends: float = 0.0,
    fees: float = 0.0,
    valuation_complete: bool = True,
    ledger_valid: bool = True,
    invested_cost: float = 0.0,
) -> AccountSummary:
    """Derive one account's summary from replayed ledger state + valued positions.

    ``net_value`` uses cost for unvalued positions (``unrealized_pnl`` is None when any
    holding lacks a price). ``total_return_pct`` is measured against ``invested_cost``.
    """
    total_market_value = float(total_market_value or 0.0)
    total_cost = float(total_cost or 0.0)
    cash = float(cash or 0.0)
    unrealized = float(unrealized_pnl) if unrealized_pnl is not None else None
    valuation_ok = valuation_complete and unrealized is not None
    net_value = total_market_value + cash if valuation_ok else total_cost + cash
    unrealized_credit = unrealized if valuation_ok and unrealized is not None else 0.0
    total_return = float(realized_pnl) + float(dividends) + unrealized_credit
    total_return_pct = _ratio_pct(total_return, invested_cost) if invested_cost > EPS else None
    position_ratio = _ratio_pct(total_market_value, total_market_value + cash)
    return AccountSummary(
        account_id=account_id,
        name=name,
        currency=currency,
        broker_label=broker_label,
        is_default=is_default,
        note=note,
        position_count=position_count,
        transaction_count=transaction_count,
        active_transaction_count=active_transaction_count,
        total_market_value=round(total_market_value, 2),
        total_cost=round(total_cost, 2),
        cash=round(cash, 2),
        net_value=round(net_value, 2),
        realized_pnl=round(float(realized_pnl), 2),
        unrealized_pnl=round(unrealized, 2) if unrealized is not None else None,
        dividends=round(float(dividends), 2),
        fees=round(float(fees), 2),
        total_return=round(total_return, 2),
        total_return_pct=total_return_pct,
        position_ratio_pct=position_ratio,
        valuation_complete=valuation_ok,
        ledger_valid=ledger_valid,
    )


def aggregate_account_summaries(
    summaries: Iterable[AccountSummary], *, invested_cost: float = 0.0
) -> AggregateSummary:
    """Sum per-account summaries into the ``ALL`` view (positions not netted across accounts)."""
    items = list(summaries)
    if not items:
        return AggregateSummary()
    valuation_ok = all(s.valuation_complete for s in items)
    total_mv = sum(s.total_market_value for s in items)
    total_cost = sum(s.total_cost for s in items)
    cash = sum(s.cash for s in items)
    realized = sum(s.realized_pnl for s in items)
    dividends = sum(s.dividends for s in items)
    fees = sum(s.fees for s in items)
    unrealized: float | None = (
        round(sum(s.unrealized_pnl or 0.0 for s in items), 2) if valuation_ok else None
    )
    net_value = total_mv + cash if valuation_ok else total_cost + cash
    total_return = (
        realized + dividends + (unrealized or 0.0) if valuation_ok else realized + dividends
    )
    return AggregateSummary(
        account_count=len(items),
        position_count=sum(s.position_count for s in items),
        transaction_count=sum(s.transaction_count for s in items),
        active_transaction_count=sum(s.active_transaction_count for s in items),
        total_market_value=round(total_mv, 2),
        total_cost=round(total_cost, 2),
        cash=round(cash, 2),
        net_value=round(net_value, 2),
        realized_pnl=round(realized, 2),
        unrealized_pnl=unrealized,
        dividends=round(dividends, 2),
        fees=round(fees, 2),
        total_return=round(total_return, 2),
        total_return_pct=_ratio_pct(total_return, invested_cost) if invested_cost > EPS else None,
        position_ratio_pct=_ratio_pct(total_mv, total_mv + cash),
        valuation_complete=valuation_ok,
        accounts=items,
    )
