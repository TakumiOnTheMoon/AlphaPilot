"""Phase M/N: portfolio attribution, board/industry weights & benchmark comparison.

Inputs are derived position snapshots (from the ledger replay) plus latest prices.
No I/O, no DB; everything here is deterministic arithmetic surfaced via
``GET /api/v1/portfolio/attribution``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from app.domain.ledger import LedgerEvent, replay_transactions
from app.domain.market_rules import detect_board_type

EPS = 1e-9
UNCLASSIFIED_INDUSTRY = "未分类"


@dataclass(frozen=True)
class AttributionInput:
    """One security's derived position snapshot used for attribution."""

    security_id: int
    code: str
    name: str
    quantity: float
    total_cost: float
    realized_pnl: float
    fees: float
    latest_close: float | None = None
    dividends: float = 0.0
    industry: str | None = None


@dataclass
class AttributionItem:
    security_id: int
    code: str
    name: str
    board_type: str
    quantity: float
    market_value: float | None
    total_cost: float
    unrealized_pnl: float | None
    realized_pnl: float
    fees: float
    contribution: float
    dividends: float = 0.0
    industry: str | None = None


@dataclass
class BoardWeight:
    board_type: str
    market_value: float
    weight_pct: float
    position_count: int


@dataclass
class IndustryWeight:
    industry: str
    market_value: float
    weight_pct: float
    position_count: int


@dataclass
class BenchmarkComparison:
    """Portfolio period return vs benchmark buy-and-hold (plus max drawdowns)."""

    start_date: date | None = None
    end_date: date | None = None
    invested_cost: float = 0.0
    portfolio_total_return_pct: float | None = None
    benchmark_total_return_pct: float | None = None
    excess_return_pct: float | None = None
    portfolio_max_drawdown_pct: float | None = None
    benchmark_max_drawdown_pct: float | None = None


@dataclass
class AttributionResult:
    items: list[AttributionItem] = field(default_factory=list)
    board_weights: list[BoardWeight] = field(default_factory=list)
    industry_weights: list[IndustryWeight] = field(default_factory=list)
    top_gainers: list[AttributionItem] = field(default_factory=list)
    top_losers: list[AttributionItem] = field(default_factory=list)
    total_market_value: float = 0.0
    total_cost: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = 0.0
    total_fees: float = 0.0
    total_dividends: float = 0.0


def compute_attribution(
    inputs: list[AttributionInput],
    *,
    top_n: int = 5,
) -> AttributionResult:
    """Compute board/industry weights, per-security contribution and top gainers/losers.

    ``contribution`` = realized PnL + cash dividends + unrealized PnL - fees for the
    security, i.e. the net profit/loss this holding has contributed to the portfolio.
    Bonus shares (`SPLIT`) add shares and dilute avg cost without cash inflow (handled
    in the ledger replay), so they never inflate contribution by themselves.
    """
    result = AttributionResult()
    total_mv = 0.0
    total_cost = 0.0
    total_unrealized = 0.0
    valuation_available = True

    for src in inputs:
        board = detect_board_type(src.code)
        market_value = src.latest_close * src.quantity if src.latest_close is not None else None
        unrealized = market_value - src.total_cost if market_value is not None else None
        if market_value is not None:
            total_mv += market_value
            assert unrealized is not None
            total_unrealized += unrealized
        else:
            valuation_available = False
        total_cost += src.total_cost
        contribution = src.realized_pnl + src.dividends + (unrealized or 0.0) - src.fees
        result.items.append(
            AttributionItem(
                security_id=src.security_id,
                code=src.code,
                name=src.name,
                board_type=board,
                quantity=src.quantity,
                market_value=market_value,
                total_cost=src.total_cost,
                unrealized_pnl=unrealized,
                realized_pnl=src.realized_pnl,
                fees=src.fees,
                contribution=contribution,
                dividends=src.dividends,
                industry=src.industry,
            )
        )
        result.realized_pnl += src.realized_pnl
        result.total_fees += src.fees
        result.total_dividends += src.dividends

    result.total_market_value = total_mv
    result.total_cost = total_cost
    result.unrealized_pnl = total_unrealized if valuation_available else None

    # Board weights aggregated by market value (only valued positions contribute).
    board_mv: dict[str, float] = {}
    board_count: dict[str, int] = {}
    for item in result.items:
        if item.market_value is not None:
            board_mv[item.board_type] = board_mv.get(item.board_type, 0.0) + item.market_value
            board_count[item.board_type] = board_count.get(item.board_type, 0) + 1
    for board, mv in board_mv.items():
        weight_pct = (mv / total_mv * 100) if total_mv > EPS else 0.0
        result.board_weights.append(
            BoardWeight(
                board_type=board,
                market_value=mv,
                weight_pct=weight_pct,
                position_count=board_count.get(board, 0),
            )
        )
    result.board_weights.sort(key=lambda b: b.market_value, reverse=True)

    # Industry weights (missing industry falls into `未分类`).
    industry_mv: dict[str, float] = {}
    industry_count: dict[str, int] = {}
    for item in result.items:
        if item.market_value is None:
            continue
        name = (item.industry or "").strip() or UNCLASSIFIED_INDUSTRY
        industry_mv[name] = industry_mv.get(name, 0.0) + item.market_value
        industry_count[name] = industry_count.get(name, 0) + 1
    for name, mv in industry_mv.items():
        weight_pct = (mv / total_mv * 100) if total_mv > EPS else 0.0
        result.industry_weights.append(
            IndustryWeight(
                industry=name,
                market_value=mv,
                weight_pct=weight_pct,
                position_count=industry_count.get(name, 0),
            )
        )
    result.industry_weights.sort(key=lambda i: i.market_value, reverse=True)

    # Top gainers / losers ranked by contribution (net PnL contribution).
    ranked = sorted(result.items, key=lambda i: i.contribution, reverse=True)
    result.top_gainers = [i for i in ranked if i.contribution > EPS][:top_n]
    result.top_losers = [i for i in reversed(ranked) if i.contribution < -EPS][:top_n]
    return result


def _latest_close(points: Sequence[tuple[date, float]], current: date) -> float | None:
    """Latest close on/before `current` from a date-sorted (date, close) series."""
    found: float | None = None
    for d, c in points:
        if d > current:
            break
        found = c
    return found


def build_portfolio_equity_series(
    events: Sequence[LedgerEvent],
    closes_by_security: Mapping[int, Sequence[tuple[date, float]]],
    dates: Sequence[date],
) -> list[tuple[date, float]]:
    """Cumulative portfolio value (invested cost + PnL) per date (pure, deterministic).

    Replays the append-only ledger prefix up to each date, then values open positions
    at the latest available close on/before that date:
        equity(d) = invested_cost + cash_flow(d) + sum(qty(d) * close(d))
    i.e. total invested capital plus cumulative profit (realized + dividends +
    unrealized - fees). Dates before the first transaction are skipped.
    """
    ordered = sorted(events, key=lambda e: (e.business_time, e.id or 0))
    series: list[tuple[date, float]] = []
    for current in sorted(set(dates)):
        prefix = [e for e in ordered if e.business_time.date() <= current]
        if not prefix:
            continue
        try:
            state = replay_transactions(prefix)
        except ValueError:
            continue
        value = state.invested_cost + state.cash_flow
        for pos in state.active_positions():
            close = _latest_close(closes_by_security.get(pos.security_id, ()), current)
            if close is not None:
                value += pos.quantity * close
        series.append((current, round(value, 2)))
    return series


def compute_benchmark_comparison(
    portfolio_equity: Sequence[tuple[date, float]],
    *,
    invested_cost: float,
    benchmark_closes: Sequence[tuple[date, float]] = (),
) -> BenchmarkComparison:
    """Compare portfolio period return vs benchmark buy-and-hold, with max drawdowns."""
    result = BenchmarkComparison(invested_cost=max(float(invested_cost), 0.0))

    if portfolio_equity:
        points = sorted(portfolio_equity, key=lambda p: p[0])
        result.start_date = points[0][0]
        result.end_date = points[-1][0]
        peak = 0.0
        max_dd = 0.0
        for _, value in points:
            peak = max(peak, value)
            if peak > 0:
                max_dd = max(max_dd, (peak - value) / peak * 100)
        result.portfolio_max_drawdown_pct = round(max_dd, 2)
        if invested_cost > EPS:
            result.portfolio_total_return_pct = round(
                (points[-1][1] - invested_cost) / invested_cost * 100, 2
            )

    bench = sorted((d, c) for d, c in benchmark_closes if c > EPS)
    if bench and result.start_date is not None and result.end_date is not None:
        bench = [p for p in bench if result.start_date <= p[0] <= result.end_date]
    if bench:
        first_close = bench[0][1]
        last_close = bench[-1][1]
        if first_close > EPS:
            result.benchmark_total_return_pct = round((last_close / first_close - 1) * 100, 2)
        peak = 0.0
        max_dd = 0.0
        for _, close in bench:
            peak = max(peak, close)
            if peak > 0:
                max_dd = max(max_dd, (peak - close) / peak * 100)
        result.benchmark_max_drawdown_pct = round(max_dd, 2)

    if (
        result.portfolio_total_return_pct is not None
        and result.benchmark_total_return_pct is not None
    ):
        result.excess_return_pct = round(
            result.portfolio_total_return_pct - result.benchmark_total_return_pct, 2
        )
    return result
