"""Phase P: pure-function portfolio risk check (monthly return matrix + concentration + drawdown).

Inputs are derived from the append-only ledger (via ``replay_transactions``) plus accepted
prices. No I/O, no DB; deterministic arithmetic surfaced via
``GET /api/v1/portfolio/risk-report``.

Conventions (surfaced in the API response):
- **Monthly return matrix**: month-over-month percentage change of the derived portfolio
  equity series (``build_portfolio_equity_series``) grouped by calendar year/month. The
  first observed month is anchored to the invested cost basis (so the first month shows
  the return since inception).
- **Concentration**: weights by market value of the active positions; CR1/CR3/CR5 =
  top-N market value share (%), HHI = sum of squared weights (0..1; 1 = single position).
  Cash share = cash / (cash + market value).
- **Drawdowns**: max drawdown over the derived equity series and the current drawdown
  from the running peak; recovery days = calendar days from the trough back to the
  previous peak (None when not yet recovered).
- **Risk hints** are deterministic threshold rules only — they are observations, NEVER
  investment advice.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

EPS = 1e-9

RISK_NOTE = (
    "风险体检基于账本派生持仓与已入库收盘价的确定性统计：月度收益 = 组合权益月度环比；"
    "集中度 CR1/CR3/CR5 为前 N 大持仓市值占比，HHI = 各持仓权重平方和（1 表示单一持仓）；"
    "回撤与修复天数基于派生权益曲线；风险提示仅为规则化阈值提醒，不构成任何买卖建议。"
)

# Deterministic (non-advice) threshold rules surfaced in the API response.
SINGLE_POSITION_WARN_PCT = 35.0
TOP3_POSITION_WARN_PCT = 70.0
CASH_LOW_WARN_PCT = 5.0
CASH_HIGH_WARN_PCT = 60.0
DRAWDOWN_WARN_PCT = 15.0
ST_LIMIT_PCT = 5.0


@dataclass(frozen=True)
class RiskPosition:
    """One active holding used by the risk check."""

    security_id: int
    code: str
    name: str
    quantity: float
    total_cost: float
    market_value: float | None
    industry: str | None = None
    is_st: bool = False
    board_type: str = "MAIN"


@dataclass
class MonthlyReturnCell:
    year: int
    month: int
    return_pct: float
    start_equity: float
    end_equity: float


@dataclass
class DrawdownInfo:
    current_drawdown_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    max_drawdown_start: date | None = None
    max_drawdown_trough: date | None = None
    recovery_days: int | None = None
    recovered: bool = False


@dataclass
class ConcentrationResult:
    total_market_value: float = 0.0
    cr1_pct: float = 0.0
    cr3_pct: float = 0.0
    cr5_pct: float = 0.0
    hhi: float | None = None
    top_positions: list[RiskPosition] = field(default_factory=list)


@dataclass
class RiskHint:
    code: str
    level: str  # info | warning
    message: str


@dataclass
class PortfolioRiskResult:
    total_market_value: float = 0.0
    total_cost: float = 0.0
    cash: float = 0.0
    cash_share_pct: float | None = None
    invested_share_pct: float | None = None
    cr1_pct: float = 0.0
    cr3_pct: float = 0.0
    cr5_pct: float = 0.0
    hhi: float | None = None
    position_count: int = 0
    top_positions: list[RiskPosition] = field(default_factory=list)
    monthly_returns: list[MonthlyReturnCell] = field(default_factory=list)
    drawdown: DrawdownInfo = field(default_factory=DrawdownInfo)
    hints: list[RiskHint] = field(default_factory=list)

    @property
    def concentrated(self) -> bool:
        return any(h.code == "single_position_concentration" for h in self.hints)


def _year_months(points: Sequence[tuple[date, float]]) -> list[tuple[int, int]]:
    seen: list[tuple[int, int]] = []
    for d, _ in points:
        key = (d.year, d.month)
        if key not in seen:
            seen.append(key)
    return seen


def compute_monthly_returns(
    equity_series: Sequence[tuple[date, float]], *, invested_cost: float = 0.0
) -> list[MonthlyReturnCell]:
    """Month-over-month return (%) of the derived equity series, ordered chronologically.

    The first observed month is anchored to ``invested_cost`` (if positive) so the first
    cell shows the return since inception; otherwise the first month is skipped.
    """
    points = sorted((d, float(v)) for d, v in equity_series if v is not None)
    if not points:
        return []
    cells: list[MonthlyReturnCell] = []
    base: float | None = invested_cost if invested_cost > EPS else None
    for year, month in _year_months(points):
        in_month = [(d, v) for d, v in points if (d.year, d.month) == (year, month)]
        if not in_month:
            continue
        end_equity = in_month[-1][1]
        if base is None or base <= EPS:
            # No usable prior anchor: start the series at this month's end value.
            base = end_equity
            continue
        return_pct = (end_equity - base) / base * 100
        cells.append(
            MonthlyReturnCell(
                year=year,
                month=month,
                return_pct=round(return_pct, 2),
                start_equity=round(base, 2),
                end_equity=round(end_equity, 2),
            )
        )
        base = end_equity
    return cells


def compute_drawdown(equity_series: Sequence[tuple[date, float]]) -> DrawdownInfo:
    """Max drawdown (+ peak/trough dates + recovery days) and current drawdown (%)."""
    points = sorted((d, float(v)) for d, v in equity_series if v is not None)
    info = DrawdownInfo()
    if not points:
        return info

    peak_value = points[0][1]
    peak_date = points[0][0]
    max_dd = 0.0
    max_peak_date = peak_date
    max_trough_date = peak_date
    max_peak_value = peak_value

    for d, value in points:
        if value > peak_value:
            peak_value = value
            peak_date = d
        if peak_value > EPS:
            dd = (peak_value - value) / peak_value * 100
            if dd > max_dd:
                max_dd = dd
                max_peak_date = peak_date
                max_peak_value = peak_value
                max_trough_date = d

    info.max_drawdown_pct = round(max_dd, 2)
    if max_dd > EPS:
        info.max_drawdown_start = max_peak_date
        info.max_drawdown_trough = max_trough_date
        for d, value in points:
            if d > max_trough_date and value >= max_peak_value - EPS:
                info.recovery_days = (d - max_trough_date).days
                info.recovered = True
                break
        if not info.recovered:
            info.recovery_days = (points[-1][0] - max_trough_date).days

    last_value = points[-1][1]
    running_peak = max(v for _, v in points)
    if running_peak > EPS:
        info.current_drawdown_pct = round((running_peak - last_value) / running_peak * 100, 2)
    return info


def compute_concentration(positions: Sequence[RiskPosition]) -> ConcentrationResult:
    """CR1/CR3/CR5 + HHI over positions ordered by market value (only valued positions)."""
    valued = [p for p in positions if p.market_value is not None and p.market_value > EPS]
    total = sum(p.market_value or 0.0 for p in valued)
    ordered = sorted(valued, key=lambda p: p.market_value or 0.0, reverse=True)
    if total <= EPS:
        return ConcentrationResult(top_positions=ordered)
    pcts = [((p.market_value or 0.0) / total) * 100 for p in ordered]
    hhi = sum((w / 100) ** 2 for w in pcts)
    return ConcentrationResult(
        total_market_value=total,
        cr1_pct=round(pcts[0], 2) if pcts else 0.0,
        cr3_pct=round(sum(pcts[:3]), 2),
        cr5_pct=round(sum(pcts[:5]), 2),
        hhi=round(hhi, 4),
        top_positions=ordered,
    )


def build_risk_hints(
    *,
    positions: Sequence[RiskPosition],
    concentration: ConcentrationResult,
    cash: float,
    total_market_value: float,
    drawdown: DrawdownInfo,
    position_count: int,
) -> list[RiskHint]:
    """Deterministic threshold hints only (observation, never investment advice)."""
    hints: list[RiskHint] = []
    cr1 = concentration.cr1_pct
    cr3 = concentration.cr3_pct
    top_positions = concentration.top_positions
    if total_market_value > EPS and cr1 > SINGLE_POSITION_WARN_PCT:
        top = top_positions[0] if top_positions else None
        label = f"{top.code} {top.name}" if top is not None else "单一持仓"
        hints.append(
            RiskHint(
                code="single_position_concentration",
                level="warning",
                message=(
                    f"单一持仓 {label} 占比 {cr1:.2f}% 超过阈值 "
                    f"{SINGLE_POSITION_WARN_PCT:.0f}%（集中度偏高，仅供参考）。"
                ),
            )
        )
    if total_market_value > EPS and cr3 > TOP3_POSITION_WARN_PCT:
        hints.append(
            RiskHint(
                code="top3_concentration",
                level="warning",
                message=(
                    f"前三大持仓合计占比 {cr3:.2f}% 超过阈值 "
                    f"{TOP3_POSITION_WARN_PCT:.0f}%（集中度偏高，仅供参考）。"
                ),
            )
        )
    if position_count > 0:
        basis = cash + total_market_value
        cash_share = cash / basis * 100 if basis > EPS else 0.0
        if cash_share < CASH_LOW_WARN_PCT:
            hints.append(
                RiskHint(
                    code="cash_low",
                    level="warning",
                    message=(
                        f"现金占比 {cash_share:.2f}% 低于阈值 "
                        f"{CASH_LOW_WARN_PCT:.0f}%（流动性缓冲较低，仅供参考）。"
                    ),
                )
            )
        elif cash_share > CASH_HIGH_WARN_PCT:
            hints.append(
                RiskHint(
                    code="cash_high",
                    level="info",
                    message=(
                        f"现金占比 {cash_share:.2f}% 高于阈值 "
                        f"{CASH_HIGH_WARN_PCT:.0f}%（仓位较轻，仅供参考）。"
                    ),
                )
            )
    if drawdown.max_drawdown_pct > DRAWDOWN_WARN_PCT:
        hints.append(
            RiskHint(
                code="drawdown_high",
                level="warning",
                message=(
                    f"历史最大回撤 {drawdown.max_drawdown_pct:.2f}% 超过阈值 "
                    f"{DRAWDOWN_WARN_PCT:.0f}%（仅供参考）。"
                ),
            )
        )
    st_positions = [p for p in positions if p.is_st and (p.market_value or 0.0) > EPS]
    if st_positions:
        st_value = sum(p.market_value or 0.0 for p in st_positions)
        share = st_value / total_market_value * 100 if total_market_value > EPS else 0.0
        codes = ", ".join(p.code for p in st_positions[:5])
        hints.append(
            RiskHint(
                code="st_exposure",
                level="warning",
                message=(
                    f"ST/风险警示持仓 {len(st_positions)} 只（{codes}），市值占比 {share:.2f}%；"
                    f"涨跌停限制 ±{ST_LIMIT_PCT:.0f}%，请关注退市/波动风险（仅供参考）。"
                ),
            )
        )
    return hints


def compute_portfolio_risk(
    positions: Sequence[RiskPosition],
    *,
    cash: float,
    equity_series: Sequence[tuple[date, float]],
    invested_cost: float = 0.0,
) -> PortfolioRiskResult:
    """Assemble the full risk report from positions, cash and the derived equity series."""
    concentration = compute_concentration(positions)
    total_mv = concentration.total_market_value
    position_count = sum(1 for p in positions if p.quantity > EPS)
    drawdown = compute_drawdown(equity_series)
    result = PortfolioRiskResult(
        total_market_value=round(total_mv, 2),
        total_cost=round(sum(p.total_cost for p in positions), 2),
        cash=round(cash, 2),
        cr1_pct=concentration.cr1_pct,
        cr3_pct=concentration.cr3_pct,
        cr5_pct=concentration.cr5_pct,
        hhi=concentration.hhi,
        position_count=position_count,
        top_positions=list(concentration.top_positions),
        monthly_returns=compute_monthly_returns(equity_series, invested_cost=invested_cost),
        drawdown=drawdown,
    )
    basis = cash + total_mv
    if basis > EPS:
        result.cash_share_pct = round(cash / basis * 100, 2)
        result.invested_share_pct = round(total_mv / basis * 100, 2)
    result.hints = build_risk_hints(
        positions=positions,
        concentration=concentration,
        cash=cash,
        total_market_value=total_mv,
        drawdown=drawdown,
        position_count=position_count,
    )
    return result
