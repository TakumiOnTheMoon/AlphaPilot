"""Phase Y Stage 3: portfolio/single-asset stress-test simulator (pure, DB-free).

Transforms a daily-return series under four built-in stress scenarios and reports
before/after metrics (total/annualized return, Sharpe, max drawdown, VaR95, CVaR95) plus
rolling risk metrics (volatility / Sharpe / max drawdown, window 60) and Top-5 drawdown
episodes (start/trough/recovery dates, depth, duration, recovery days).

Scenarios (deterministic, no external data / no network):
- ``equity_crash_20``: one-shot -20% shock plus volatility amplification ×1.5.
- ``vol_spike_2x``: deterministic block-bootstrap resample with volatility scaled ×2.
- ``correlation_to_one``: portfolio diversification collapses to perfectly correlated
  (portfolio volatility moves toward the weighted-average standalone volatility).
- ``liquidity_slippage``: extra trading cost (15 / 30 bps per trade round-trip).

Pure functions only — never touches the ledger or places orders.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field

TRADING_DAYS_PER_YEAR = 252
DEFAULT_RISK_FREE_RATE = 0.02
EPS = 1e-12

STRESS_NOTE = (
    "压力测试为纯参数/历史收益率冲击模拟（固定随机种子，确定性可复现），"
    "仅用于评估极端行情下的抗压能力与回撤来源，不构成投资建议或收益保证。"
)

SCENARIO_LABELS: dict[str, str] = {
    "equity_crash_20": "急跌 -20%（波动率×1.5）",
    "vol_spike_2x": "波动率翻倍（重采样）",
    "correlation_to_one": "相关性收敛至 1.0",
    "liquidity_slippage": "高滑点（+15/30bps）",
}

SCENARIO_ORDER: tuple[str, ...] = (
    "equity_crash_20",
    "vol_spike_2x",
    "correlation_to_one",
    "liquidity_slippage",
)


@dataclass(frozen=True)
class StressScenarioResult:
    scenario: str
    label: str
    before: dict[str, float | None]
    after: dict[str, float | None]
    equity_curve: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class DrawdownEpisode:
    start_date: str
    trough_date: str
    recovery_date: str | None
    depth_pct: float
    duration_days: int
    recovery_days: int | None
    recovered: bool


@dataclass
class RiskStressResult:
    scenarios: list[StressScenarioResult]
    rolling: list[dict[str, float | str]]
    top_drawdowns: list[DrawdownEpisode]
    window: int = 60
    notice: str = STRESS_NOTE


def _equity_from_returns(returns: Sequence[float]) -> list[float]:
    equity = [1.0]
    for r in returns:
        equity.append(equity[-1] * (1.0 + r))
    return equity


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: Sequence[float]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def _max_drawdown_pct(equity: Sequence[float]) -> float:
    peak = 0.0
    max_dd = 0.0
    for v in equity:
        peak = max(peak, v)
        if peak > EPS:
            max_dd = max(max_dd, (peak - v) / peak * 100.0)
    return round(max_dd, 4)


def _sharpe(returns: Sequence[float], risk_free_rate: float) -> float:
    if len(returns) < 2:
        return 0.0
    sd = _stdev(returns)
    if sd <= EPS:
        return 0.0
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    excess = _mean([r - daily_rf for r in returns])
    return round((excess / sd) * math.sqrt(TRADING_DAYS_PER_YEAR), 4)


def _tail_risk(returns: Sequence[float], alpha: float = 0.05) -> tuple[float | None, float | None]:
    """VaR95 and CVaR95 (as negative loss fractions) from the lower tail of daily returns."""
    if len(returns) < 2:
        return None, None
    ordered = sorted(returns)
    cut = max(1, int(math.ceil(alpha * len(ordered))))
    tail = ordered[:cut]
    var = tail[-1]
    cvar = _mean(tail)
    return round(var, 6), round(cvar, 6)


def _metrics_from_returns(
    returns: Sequence[float], *, risk_free_rate: float
) -> dict[str, float | None]:
    equity = _equity_from_returns(returns)
    total_return = (equity[-1] - 1.0) * 100.0 if equity else 0.0
    n = len(returns)
    annualized = (
        (equity[-1] ** (TRADING_DAYS_PER_YEAR / n) - 1.0) * 100.0
        if n > 0 and equity[-1] > 0
        else 0.0
    )
    var, cvar = _tail_risk(returns)
    return {
        "total_return_pct": round(total_return, 4),
        "annualized_return_pct": round(annualized, 4),
        "sharpe_ratio": _sharpe(returns, risk_free_rate),
        "max_drawdown_pct": _max_drawdown_pct(equity),
        "var_95": var,
        "cvar_95": cvar,
    }


def _amplify_volatility(returns: Sequence[float], factor: float) -> list[float]:
    m = _mean(returns)
    return [m + (r - m) * factor for r in returns]


def _apply_crash_20(returns: Sequence[float]) -> list[float]:
    """One-shot -20% shock at the series midpoint plus volatility amplification ×1.5."""
    out = _amplify_volatility(returns, 1.5)
    if out:
        mid = len(out) // 2
        out[mid] = out[mid] - 0.20
    return out


def _apply_vol_spike_2x(returns: Sequence[float], *, seed: int = 42, block: int = 5) -> list[float]:
    """Deterministic block-bootstrap resample with volatility scaled ×2."""
    if not returns:
        return []
    rng = random.Random(seed)
    n = len(returns)
    out: list[float] = []
    while len(out) < n:
        start = rng.randrange(0, n)
        for j in range(block):
            out.append(returns[(start + j) % n])
    out = out[:n]
    return _amplify_volatility(out, 2.0)


def _apply_liquidity_slippage(returns: Sequence[float], extra_bps: float = 15.0) -> list[float]:
    """Deduct extra cost on each sign-change/turn (proxy for a trade round-trip)."""
    out = list(returns)
    cost = extra_bps / 10000.0
    prev_sign = 0
    for i, r in enumerate(out):
        sign = 1 if r > 0 else (-1 if r < 0 else 0)
        if sign != 0 and sign != prev_sign:
            out[i] = r - cost
        prev_sign = sign or prev_sign
    return out


def _apply_correlation_to_one(
    portfolio_returns: Sequence[float],
    component_returns: Sequence[Sequence[float]] | None,
) -> list[float]:
    """Diversification collapses to perfect correlation.

    With components: the portfolio's volatility is scaled up to the weighted-average
    standalone volatility (dispersion benefit lost), preserving mean return. When the
    original portfolio vol is ~0 (perfect hedge) we synthesise a deterministic series at the
    standalone volatility. Without components: volatility is scaled ×1.3 as a proxy.
    """
    if not portfolio_returns:
        return []
    mean = _mean(portfolio_returns)
    port_vol = _stdev(portfolio_returns)
    target_vol = port_vol * 1.3
    if component_returns:
        standalone = [_stdev(comp) for comp in component_returns if len(comp) >= 2]
        if standalone:
            target_vol = max(target_vol, _mean(standalone))
    if port_vol <= EPS:
        if target_vol <= EPS:
            return list(portfolio_returns)
        # Deterministic zero-mean unit-ish pattern scaled to target volatility.
        n = len(portfolio_returns)
        pattern = [math.sin(i * 0.7 + 0.3) for i in range(n)]
        p_sd = _stdev(pattern)
        if p_sd <= EPS:
            return list(portfolio_returns)
        scale = target_vol / p_sd
        return [mean + p * scale for p in pattern]
    scale = target_vol / port_vol
    return [mean + (r - mean) * scale for r in portfolio_returns]


def _rolling_metrics(
    returns: Sequence[float], *, window: int, risk_free_rate: float
) -> list[dict[str, float | str]]:
    """Rolling volatility / Sharpe / max-drawdown (by bar index; no dates available)."""
    n = len(returns)
    if window < 2 or n < window:
        return []
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    out: list[dict[str, float | str]] = []
    for end in range(window, n + 1):
        chunk = list(returns[end - window : end])
        mean = _mean(chunk)
        sd = _stdev(chunk)
        vol = sd * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
        sharpe = ((mean - daily_rf) / sd * math.sqrt(TRADING_DAYS_PER_YEAR)) if sd > EPS else 0.0
        dd = _max_drawdown_pct(_equity_from_returns(chunk))
        out.append(
            {
                "index": end - 1,
                "rolling_volatility_pct": round(vol, 4),
                "rolling_sharpe": round(sharpe, 4),
                "rolling_max_drawdown_pct": dd,
            }
        )
    return out


def _top_drawdowns(
    returns: Sequence[float],
    dates: Sequence[str] | None,
    *,
    top_n: int = 5,
) -> list[DrawdownEpisode]:
    """Top-N drawdown episodes from a return series (peak -> trough -> recovery)."""
    equity = _equity_from_returns(returns)
    labels = list(dates) if dates else [str(i) for i in range(len(equity))]
    episodes: list[DrawdownEpisode] = []
    peak_val = equity[0]
    peak_idx = 0
    in_dd = False
    trough_val = peak_val
    trough_idx = 0
    for i in range(1, len(equity)):
        v = equity[i]
        if not in_dd:
            if v < peak_val - EPS:
                in_dd = True
                trough_val = v
                trough_idx = i
            elif v > peak_val:
                peak_val = v
                peak_idx = i
            continue
        if v < trough_val:
            trough_val = v
            trough_idx = i
        if v >= peak_val - EPS:
            episodes.append(_make_episode(labels, peak_idx, trough_idx, i, peak_val, trough_val))
            in_dd = False
            if v > peak_val:
                peak_val = v
                peak_idx = i
    if in_dd:
        episodes.append(_make_episode(labels, peak_idx, trough_idx, None, peak_val, trough_val))
    episodes.sort(key=lambda ep: (-ep.depth_pct, ep.start_date, ep.trough_date))
    return episodes[: max(0, int(top_n))]


def _make_episode(
    labels: Sequence[str],
    peak_idx: int,
    trough_idx: int,
    recovery_idx: int | None,
    peak_val: float,
    trough_val: float,
) -> DrawdownEpisode:
    depth = (peak_val - trough_val) / peak_val * 100.0 if peak_val > EPS else 0.0
    start_date = labels[peak_idx] if peak_idx < len(labels) else str(peak_idx)
    trough_date = labels[trough_idx] if trough_idx < len(labels) else str(trough_idx)
    recovery_date = (
        labels[recovery_idx] if recovery_idx is not None and recovery_idx < len(labels) else None
    )
    duration_days = max(0, trough_idx - peak_idx)
    recovery_days = max(0, recovery_idx - trough_idx) if recovery_idx is not None else None
    return DrawdownEpisode(
        start_date=start_date,
        trough_date=trough_date,
        recovery_date=recovery_date,
        depth_pct=round(depth, 4),
        duration_days=duration_days,
        recovery_days=recovery_days,
        recovered=recovery_idx is not None,
    )


def run_stress_test(
    returns: Sequence[float],
    *,
    dates: Sequence[str] | None = None,
    component_returns: Sequence[Sequence[float]] | None = None,
    scenarios: Sequence[str] | None = None,
    window: int = 60,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    seed: int = 42,
) -> RiskStressResult:
    """Run the 4 built-in stress scenarios + rolling risk + Top-5 drawdown episodes."""
    base = list(returns)
    before = _metrics_from_returns(base, risk_free_rate=risk_free_rate)
    selected = list(scenarios) if scenarios else list(SCENARIO_ORDER)
    results: list[StressScenarioResult] = []
    for name in selected:
        if name == "equity_crash_20":
            shocked = _apply_crash_20(base)
        elif name == "vol_spike_2x":
            shocked = _apply_vol_spike_2x(base, seed=seed)
        elif name == "correlation_to_one":
            shocked = _apply_correlation_to_one(base, component_returns)
        elif name == "liquidity_slippage":
            shocked = _apply_liquidity_slippage(base, 15.0)
        else:
            raise ValueError(f"未知压力情景: {name}")
        after = _metrics_from_returns(shocked, risk_free_rate=risk_free_rate)
        results.append(
            StressScenarioResult(
                scenario=name,
                label=SCENARIO_LABELS.get(name, name),
                before=before,
                after=after,
                equity_curve=[round(v, 4) for v in _equity_from_returns(shocked)],
            )
        )
    return RiskStressResult(
        scenarios=results,
        rolling=_rolling_metrics(base, window=window, risk_free_rate=risk_free_rate),
        top_drawdowns=_top_drawdowns(base, dates, top_n=5),
        window=window,
        notice=STRESS_NOTE,
    )
