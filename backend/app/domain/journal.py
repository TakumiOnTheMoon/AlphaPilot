"""Phase O: pure-function trading journal statistics (FIFO closed-trade matching).

Input = the append-only ledger events (same facts replayed by ``replay_transactions``).
Every SELL is matched FIFO against the open BUY/RIGHTS lots of that security to derive
a *closed trade* (entry → exit) with realized PnL, holding days and turnover. WRITES
nothing; purely derived statistics surfaced via ``GET /api/v1/portfolio/journal-stats``.

Conventions (surfaced in the API response):
- Reversal rows and reversed facts are skipped, exactly like the ledger replay.
- BUY / RIGHTS add lots (fee-inclusive cost per share); SPLIT scales lot quantities
  (diluting per-share cost, total cost unchanged); SELL consumes lots FIFO and its
  charges are allocated to the closed trade; DIVIDEND / FEE do not open or close trades
  (dividends are reported separately, not per trade).
- A SELL produces one closed-trade record per (sell, matched lot) pair; partial exits
  therefore count as separate closed trades.
- Win rate = winning closed trades / total closed trades; profit/loss ratio (盈亏比) =
  average win / |average loss|; fee ratio = total fees / total buy-side turnover.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.db.enums import TransactionType
from app.domain.ledger import EPS, LedgerEvent

TERMINAL_MODES = frozenset({"ALL", "1M", "3M", "6M", "YTD", "1Y"})
MODE_LABELS: dict[str, str] = {
    "ALL": "全部",
    "1M": "近 1 月",
    "3M": "近 3 月",
    "6M": "近 6 月",
    "YTD": "年初至今",
    "1Y": "近 1 年",
}

JOURNAL_NOTE = (
    "交易日志统计基于账本流水按 FIFO（先进先出）配对卖出与买入成本派生的已平仓交易；"
    "胜率 = 盈利平仓次数 / 总平仓次数，盈亏比 = 平均盈利 / |平均亏损|，"
    "换手 = (买入成交额 + 卖出成交额) / 累计投入成本，费用率 = 累计费用 / 买入成交额。"
    "仅作个人复盘统计，不构成投资建议。"
)


@dataclass
class ClosedTrade:
    security_id: int
    open_time: datetime
    close_time: datetime
    quantity: float
    entry_price: float
    exit_price: float
    pnl: float
    fees: float
    holding_days: int
    return_pct: float


@dataclass
class JournalStats:
    closed_trade_count: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate_pct: float | None = None
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_loss_ratio: float | None = None
    avg_holding_days: float | None = None
    max_win: float = 0.0
    max_loss: float = 0.0
    realized_pnl: float = 0.0
    total_fees: float = 0.0
    dividends: float = 0.0
    invested_cost: float = 0.0
    buy_turnover: float = 0.0
    sell_turnover: float = 0.0
    turnover_ratio: float | None = None
    fee_ratio_pct: float | None = None
    open_position_count: int = 0
    trades: list[ClosedTrade] = field(default_factory=list)


@dataclass
class _Lot:
    quantity: float
    cost_per_share: float
    opened_at: datetime


def _charges(event: LedgerEvent) -> float:
    return float(event.fee or 0.0) + float(event.tax or 0.0) + float(event.other_fee or 0.0)


def _normalize_time(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def range_start(mode: str, *, now: datetime) -> datetime | None:
    """Resolve a range mode (1M/3M/6M/YTD/1Y/ALL) to a UTC start datetime, or None."""
    key = (mode or "ALL").upper()
    if key not in TERMINAL_MODES or key == "ALL":
        return None
    now = _normalize_time(now)
    if key == "1M":
        return now - timedelta(days=30)
    if key == "3M":
        return now - timedelta(days=90)
    if key == "6M":
        return now - timedelta(days=180)
    if key == "YTD":
        return datetime(now.year, 1, 1, tzinfo=UTC)
    if key == "1Y":
        return now - timedelta(days=365)
    return None


def compute_journal_stats(
    events: Iterable[LedgerEvent], *, since: datetime | None = None
) -> JournalStats:
    """FIFO-match sells against buy/rights lots and derive closed-trade statistics.

    ``since`` (optional) restricts the *statistics* to closed trades whose exit time is
    on/after it; lots are always built from the full history so FIFO matching stays correct.
    """
    ordered = sorted(events, key=lambda e: (_normalize_time(e.business_time), e.id or 0))
    reversed_ids = {
        e.reverses_tx_id
        for e in ordered
        if e.tx_type == TransactionType.REVERSAL and e.reverses_tx_id is not None
    }

    lots: dict[int, list[_Lot]] = {}
    stats = JournalStats()
    for event in ordered:
        if event.tx_type == TransactionType.REVERSAL:
            continue
        if event.id is not None and event.id in reversed_ids:
            continue
        charges = _charges(event)
        stats.total_fees += charges

        if event.tx_type in (TransactionType.BUY, TransactionType.RIGHTS):
            sid = int(event.security_id or 0)
            qty = float(event.quantity or 0.0)
            price = float(event.price or 0.0)
            if qty <= EPS or price <= EPS:
                continue
            stats.invested_cost += qty * price + charges
            stats.buy_turnover += qty * price
            lots.setdefault(sid, []).append(
                _Lot(
                    quantity=qty,
                    cost_per_share=(qty * price + charges) / qty,
                    opened_at=_normalize_time(event.business_time),
                )
            )
        elif event.tx_type == TransactionType.DIVIDEND:
            qty = float(event.quantity or 0.0)
            price = float(event.price or 0.0)
            if qty > EPS and price >= -EPS:
                stats.dividends += qty * price - charges
        elif event.tx_type == TransactionType.SPLIT:
            sid = int(event.security_id or 0)
            ratio = float(event.quantity or 0.0)
            if ratio > EPS:
                for lot in lots.get(sid, []):
                    lot.quantity += lot.quantity * ratio
                    lot.cost_per_share = lot.cost_per_share / (1 + ratio)
        elif event.tx_type == TransactionType.SELL:
            sid = int(event.security_id or 0)
            sell_qty = float(event.quantity or 0.0)
            remaining = sell_qty
            price = float(event.price or 0.0)
            if sell_qty <= EPS or price <= EPS:
                continue
            stats.sell_turnover += sell_qty * price
            close_time = _normalize_time(event.business_time)
            open_lots = lots.get(sid, [])
            while remaining > EPS and open_lots:
                lot = open_lots[0]
                matched = min(remaining, lot.quantity)
                sell_share_charge = charges * (matched / sell_qty)
                cost_basis = matched * lot.cost_per_share
                realized = matched * price - sell_share_charge - cost_basis
                holding_days = max(0, (close_time - lot.opened_at).days)
                return_pct = round(realized / cost_basis * 100, 2) if cost_basis > EPS else 0.0
                stats.trades.append(
                    ClosedTrade(
                        security_id=sid,
                        open_time=lot.opened_at,
                        close_time=close_time,
                        quantity=matched,
                        entry_price=lot.cost_per_share,
                        exit_price=price,
                        pnl=realized,
                        fees=sell_share_charge,
                        holding_days=holding_days,
                        return_pct=return_pct,
                    )
                )
                lot.quantity -= matched
                remaining -= matched
                if lot.quantity <= EPS:
                    open_lots.pop(0)

    trades = stats.trades
    if since is not None:
        trades = [t for t in trades if t.close_time >= since]
        stats.trades = trades
    stats.realized_pnl = sum(t.pnl for t in trades)
    stats.closed_trade_count = len(trades)
    wins = [t.pnl for t in trades if t.pnl > EPS]
    losses = [t.pnl for t in trades if t.pnl < -EPS]
    stats.winning_trades = len(wins)
    stats.losing_trades = len(losses)
    if trades:
        stats.win_rate_pct = round(len(wins) / len(trades) * 100, 2)
        stats.avg_holding_days = round(sum(t.holding_days for t in trades) / len(trades), 2)
    if wins:
        stats.avg_win = round(sum(wins) / len(wins), 2)
        stats.max_win = round(max(wins), 2)
    if losses:
        stats.avg_loss = round(sum(losses) / len(losses), 2)
        stats.max_loss = round(min(losses), 2)
    if stats.avg_win > EPS and stats.avg_loss < -EPS:
        stats.profit_loss_ratio = round(stats.avg_win / abs(stats.avg_loss), 2)
    if stats.invested_cost > EPS:
        stats.turnover_ratio = round(
            (stats.buy_turnover + stats.sell_turnover) / stats.invested_cost, 2
        )
    if stats.buy_turnover > EPS:
        stats.fee_ratio_pct = round(stats.total_fees / stats.buy_turnover * 100, 4)
    stats.open_position_count = sum(
        1 for lot_list in lots.values() if any(lot.quantity > EPS for lot in lot_list)
    )
    # Newest closed trade first for display convenience.
    stats.trades.sort(key=lambda t: (t.close_time, t.security_id), reverse=True)
    return stats
