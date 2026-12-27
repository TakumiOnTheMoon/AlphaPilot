"""A20: pure-Python deterministic Monte Carlo simulation engine (zero DB/IO).

Bootstrap (historical resampling, preserves fat tails) and normal (parametric) modes with
fixed-seed random.Random for 100% reproducibility. Outputs quantile fan curves and tail risk
metrics (VaR/CVaR, loss probability, drawdown breach probabilities). Research aid only.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from typing import Any

EPS = 1e-12
SAMPLE_PATH_LIMIT = 20
MC_NOTICE = (
    "蒙特卡洛路径基于历史日收益有放回重采样或正态参数模拟，固定 seed 可复现；"
    "仅用于尾部风险研究辅助，不构成收益承诺或投资建议。"
)


def _quantile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    pos = (len(sorted_values) - 1) * max(0.0, min(1.0, q))
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def run_portfolio_monte_carlo(
    daily_returns: Sequence[float],
    *,
    horizon_days: int = 120,
    num_paths: int = 500,
    initial_capital: float = 100000.0,
    seed: int = 42,
    mode: str = "bootstrap",
    include_sample_paths: bool = False,
) -> dict[str, Any]:
    """Simulate deterministic portfolio paths and compute quantile cone + tail risk."""
    if mode not in ("bootstrap", "normal"):
        raise ValueError("mode 仅支持 bootstrap 或 normal")
    if horizon_days < 1 or horizon_days > 2520:
        raise ValueError("horizon_days 必须在 1~2520 之间")
    if num_paths < 1 or num_paths > 10000:
        raise ValueError("num_paths 必须在 1~10000 之间")
    if initial_capital <= 0:
        raise ValueError("initial_capital 必须 > 0")
    hist = [float(v) for v in daily_returns if v is not None and math.isfinite(float(v))]
    if len(hist) < 2:
        raise ValueError("历史日收益至少需要 2 个有效值")
    hist = [max(-0.99, v) for v in hist]
    rng = random.Random(seed)
    mean = statistics.mean(hist)
    std = statistics.stdev(hist) if len(hist) >= 2 else 0.0

    paths: list[list[float]] = []
    terminal_values: list[float] = []
    max_drawdowns: list[float] = []
    for _ in range(num_paths):
        equity = initial_capital
        peak = equity
        max_dd = 0.0
        curve = [equity]
        for _ in range(horizon_days):
            r = rng.choice(hist) if mode == "bootstrap" else rng.gauss(mean, std)
            equity *= 1.0 + max(-0.99, r)
            peak = max(peak, equity)
            if peak > 0:
                max_dd = max(max_dd, (peak - equity) / peak)
            curve.append(equity)
        paths.append(curve)
        terminal_values.append(equity)
        max_drawdowns.append(max_dd)

    curves: dict[float, list[float]] = {q: [] for q in (0.10, 0.25, 0.50, 0.75, 0.90)}
    for t in range(horizon_days + 1):
        vals = sorted(p[t] for p in paths)
        for q, curve in curves.items():
            curve.append(round(_quantile(vals, q), 4))

    terminal_returns = sorted(v / initial_capital - 1.0 for v in terminal_values)
    var_95 = max(0.0, -_quantile(terminal_returns, 0.05) * 100.0)
    cutoff = max(1, int(math.ceil(len(terminal_returns) * 0.05)))
    worst = terminal_returns[:cutoff]
    cvar_95 = max(var_95, -statistics.mean(worst) * 100.0)
    out: dict[str, Any] = {
        "seed": seed,
        "mode": mode,
        "num_paths": num_paths,
        "horizon_days": horizon_days,
        "initial_capital": initial_capital,
        "p10_curve": curves[0.10],
        "p25_curve": curves[0.25],
        "p50_curve": curves[0.50],
        "p75_curve": curves[0.75],
        "p90_curve": curves[0.90],
        "var_95": round(var_95, 4),
        "cvar_95": round(cvar_95, 4),
        "prob_loss": round(sum(1 for v in terminal_values if v < initial_capital) / num_paths, 6),
        "prob_drawdown_10": round(sum(1 for d in max_drawdowns if d >= 0.10) / num_paths, 6),
        "prob_drawdown_20": round(sum(1 for d in max_drawdowns if d >= 0.20) / num_paths, 6),
        "median_terminal_return": round(
            (_quantile([v / initial_capital - 1.0 for v in terminal_values], 0.5)) * 100.0, 4
        ),
        "notice": MC_NOTICE,
    }
    if include_sample_paths:
        out["sample_paths"] = [[round(v, 4) for v in curve] for curve in paths[:SAMPLE_PATH_LIMIT]]
    return out
