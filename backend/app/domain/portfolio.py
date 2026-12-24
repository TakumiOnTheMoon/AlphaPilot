"""Phase M: portfolio attribution & board-weight pure functions.

Inputs are derived position snapshots (from the ledger replay) plus latest prices.
No I/O, no DB; everything here is deterministic arithmetic surfaced via
``GET /api/v1/portfolio/attribution``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.market_rules import detect_board_type

EPS = 1e-9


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


@dataclass
class BoardWeight:
    board_type: str
    market_value: float
    weight_pct: float
    position_count: int


@dataclass
class AttributionResult:
    items: list[AttributionItem] = field(default_factory=list)
    board_weights: list[BoardWeight] = field(default_factory=list)
    top_gainers: list[AttributionItem] = field(default_factory=list)
    top_losers: list[AttributionItem] = field(default_factory=list)
    total_market_value: float = 0.0
    total_cost: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float | None = 0.0
    total_fees: float = 0.0


def compute_attribution(
    inputs: list[AttributionInput],
    *,
    top_n: int = 5,
) -> AttributionResult:
    """Compute board weights, per-security contribution and top gainers/losers.

    ``contribution`` = realized PnL + unrealized PnL - fees for the security, i.e. the
    net profit/loss this holding has contributed to the portfolio so far.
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
        contribution = src.realized_pnl + (unrealized or 0.0) - src.fees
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
            )
        )
        result.realized_pnl += src.realized_pnl
        result.total_fees += src.fees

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

    # Top gainers / losers ranked by contribution (net PnL contribution).
    ranked = sorted(result.items, key=lambda i: i.contribution, reverse=True)
    result.top_gainers = [i for i in ranked if i.contribution > EPS][:top_n]
    result.top_losers = [i for i in reversed(ranked) if i.contribution < -EPS][:top_n]
    return result
