"""F16-F18: multi-asset rebalance backtest, walk-forward, stress & exports (read-only)."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.api.research import _trusted_analytics_bars
from app.db.models import SecurityMaster
from app.domain.portfolio_backtest import (
    ALLOCATION_METHODS,
    REBALANCE_FREQUENCIES,
    run_portfolio_rebalance_backtest,
    run_portfolio_walk_forward,
    solve_target_weights,
)
from app.domain.portfolio_optimizer import custom_weights as validate_custom_weights
from app.services.batch_guards import enforce_batch_limit
from app.services.csv_export import safe_csv_response

router = APIRouter(tags=["portfolio"])

MIN_COMMON_DAYS = 20
PORTFOLIO_NOTE = (
    "组合工作室为纯研究模拟：基于已入库可信日线，严格以调仓日前一日数据求解目标权重，"
    "不构成投资建议，不写账本、不触发交易。"
)


def _error(
    status: int, code: str, message: str, detail: dict[str, Any] | None = None
) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"error": {"code": code, "message": message, "detail": detail or {}}},
    )


class PortfolioBacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    rebalance_freq: str = Field(
        default="monthly", pattern="^(daily|weekly|monthly|quarterly|buy_and_hold)$"
    )
    allocation_method: str = Field(default="equal_weight")
    lookback_days: int = Field(default=60, ge=2, le=500)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    initial_capital: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    custom_weights: dict[str, float] | None = None
    shrinkage: float = Field(default=0.1, ge=0, le=1)


def load_aligned_data(
    db: Session,
    symbols: list[int],
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[list[str], list[list[float]], list[str]]:
    """Return (common_dates, N×T close matrix, symbols) for the requested assets."""
    ids = enforce_batch_limit(
        list(dict.fromkeys(symbols)), name="symbols", min_items=2, max_items=20
    )
    secs = {
        s.security_id: s
        for s in db.execute(select(SecurityMaster).where(SecurityMaster.security_id.in_(ids)))
        .scalars()
        .all()
    }
    missing = [i for i in ids if i not in secs]
    if missing:
        raise _error(422, "unknown_symbols", f"标的不存在: {missing}")
    maps: list[dict[str, float]] = []
    for sid in ids:
        bars = [
            b
            for b in _trusted_analytics_bars(db, sid)
            if (start_date is None or b.trade_date >= start_date)
            and (end_date is None or b.trade_date <= end_date)
        ]
        maps.append({b.trade_date.isoformat(): float(b.close) for b in bars})
    common = sorted(set.intersection(*(set(m) for m in maps))) if maps else []
    if len(common) < MIN_COMMON_DAYS:
        raise _error(
            422,
            "insufficient_common_days",
            f"共同有效交易日仅 {len(common)} 天（需 ≥ {MIN_COMMON_DAYS} 天）",
            {"required": MIN_COMMON_DAYS, "received": len(common)},
        )
    close_matrix = [[m[d] for d in common] for m in maps]
    return common, close_matrix, [str(sid) for sid in ids]


@router.post("/portfolio/backtest")
def portfolio_backtest(
    payload: PortfolioBacktestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Multi-asset drift-and-rebalance backtest with strict historical weight solving."""
    if payload.allocation_method not in ALLOCATION_METHODS:
        raise _error(422, "validation_error", f"不支持的权重优化方法: {payload.allocation_method}")
    if payload.rebalance_freq not in REBALANCE_FREQUENCIES:
        raise _error(422, "validation_error", f"不支持的再平衡频率: {payload.rebalance_freq}")
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    if payload.max_weight < 1.0 / len(symbols) - 1e-9:
        raise _error(422, "validation_error", "max_weight 必须 >= 1/N")
    if payload.allocation_method == "custom_weights":
        try:
            validate_custom_weights(symbols, payload.custom_weights or {})
        except ValueError as exc:
            raise _error(422, "validation_error", str(exc)) from exc
    try:
        result = run_portfolio_rebalance_backtest(
            dates,
            close_matrix,
            symbols,
            rebalance_freq=payload.rebalance_freq,
            allocation_method=payload.allocation_method,
            lookback_days=payload.lookback_days,
            max_weight=payload.max_weight,
            initial_capital=payload.initial_capital,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
            custom_weights_map=payload.custom_weights,
            shrinkage=payload.shrinkage,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return {**result, "notice": PORTFOLIO_NOTE}


class PortfolioWalkForwardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    train_days: int = Field(default=90, ge=30, le=500)
    test_days: int = Field(default=30, ge=10, le=250)
    allocation_method: str = Field(default="inverse_vol")
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    initial_capital: float = Field(default=100000.0, gt=0, le=100000000.0)
    shrinkage: float = Field(default=0.1, ge=0, le=1)


@router.post("/portfolio/walk-forward")
def portfolio_walk_forward(
    payload: PortfolioWalkForwardRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Rolling out-of-sample optimizer validation (read-only)."""
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    try:
        return run_portfolio_walk_forward(
            dates,
            close_matrix,
            symbols,
            train_days=payload.train_days,
            test_days=payload.test_days,
            allocation_method=payload.allocation_method,
            max_weight=payload.max_weight,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
            initial_capital=payload.initial_capital,
            shrinkage=payload.shrinkage,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


# ---- F18: stress test, Markdown report & rebalance CSV ----


class PortfolioStressRequest(PortfolioBacktestRequest):
    weights: dict[str, float] | None = None


def _aligned_backtest(
    db: Session, payload: PortfolioBacktestRequest
) -> tuple[list[str], list[list[float]], list[str], dict[str, Any]]:
    if payload.allocation_method not in ALLOCATION_METHODS:
        raise _error(422, "validation_error", f"不支持的权重优化方法: {payload.allocation_method}")
    if payload.rebalance_freq not in REBALANCE_FREQUENCIES:
        raise _error(422, "validation_error", f"不支持的再平衡频率: {payload.rebalance_freq}")
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    if payload.max_weight < 1.0 / len(symbols) - 1e-9:
        raise _error(422, "validation_error", "max_weight 必须 >= 1/N")
    if payload.allocation_method == "custom_weights":
        try:
            validate_custom_weights(symbols, payload.custom_weights or {})
        except ValueError as exc:
            raise _error(422, "validation_error", str(exc)) from exc
    try:
        result = run_portfolio_rebalance_backtest(
            dates,
            close_matrix,
            symbols,
            rebalance_freq=payload.rebalance_freq,
            allocation_method=payload.allocation_method,
            lookback_days=payload.lookback_days,
            max_weight=payload.max_weight,
            initial_capital=payload.initial_capital,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
            custom_weights_map=payload.custom_weights,
            shrinkage=payload.shrinkage,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return dates, close_matrix, symbols, result


@router.post("/portfolio/stress-test")
def portfolio_stress_test(
    payload: PortfolioStressRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Deterministic 4-scenario stress test from current target weights & covariance."""
    from app.domain.portfolio_stress import run_portfolio_stress_test

    dates, close_matrix, symbols, _ = _aligned_backtest(db, payload)
    try:
        if payload.weights is not None:
            weights = validate_custom_weights(symbols, payload.weights)
        else:
            returns = [
                [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
                for row in close_matrix
            ]
            weights = solve_target_weights(
                symbols,
                [r[-payload.lookback_days :] for r in returns],
                allocation_method=payload.allocation_method,
                lookback_days=payload.lookback_days,
                max_weight=payload.max_weight,
                custom=payload.custom_weights,
                shrinkage=payload.shrinkage,
            )
        return run_portfolio_stress_test(
            dates, close_matrix, symbols, weights, shrinkage=payload.shrinkage
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


@router.post("/portfolio/report/export.md")
def portfolio_report_export_md(
    payload: PortfolioBacktestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Structured Markdown research report (read-only, no-store)."""
    from app.domain.portfolio_stress import run_portfolio_stress_test

    dates, close_matrix, symbols, result = _aligned_backtest(db, payload)
    returns = [
        [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
        for row in close_matrix
    ]
    weights = solve_target_weights(
        symbols,
        [r[-payload.lookback_days :] for r in returns],
        allocation_method=payload.allocation_method,
        lookback_days=payload.lookback_days,
        max_weight=payload.max_weight,
        custom=payload.custom_weights,
        shrinkage=payload.shrinkage,
    )
    stress = run_portfolio_stress_test(
        dates, close_matrix, symbols, weights, shrinkage=payload.shrinkage
    )
    wf = run_portfolio_walk_forward(
        dates,
        close_matrix,
        symbols,
        train_days=min(90, max(30, len(dates) // 3)),
        test_days=min(30, max(10, len(dates) // 6)),
        allocation_method="equal_weight"
        if payload.allocation_method == "custom_weights"
        else payload.allocation_method,
        max_weight=payload.max_weight,
        fee_bps=payload.fee_bps,
        slippage_bps=payload.slippage_bps,
        shrinkage=payload.shrinkage,
    )
    m, bm = result["metrics"], result["benchmark_metrics"]
    lines = [
        "# 多资产组合再平衡研究报告",
        "",
        "> **研究模拟用途，不构成投资建议**；不写账本、不触发交易。",
        "",
        "## 1. 资产池与参数",
        f"- 资产池：{', '.join(symbols)}（共 {len(symbols)} 只）",
        f"- 区间：{dates[0]} ~ {dates[-1]}（{len(dates)} 个共同交易日）",
        f"- 再平衡频率：{payload.rebalance_freq}；权重方法：{payload.allocation_method}",
        f"- 回看窗口：{payload.lookback_days} 日；单资产上限：{payload.max_weight:.2f}；手续费 {payload.fee_bps} bps / 滑点 {payload.slippage_bps} bps",
        "",
        "## 2. 核心绩效对比",
        "| 指标 | 组合 | 等权基准 | 差值 |",
        "| --- | ---: | ---: | ---: |",
        f"| 总收益 (%) | {m['total_return_pct']:.2f} | {bm['total_return_pct']:.2f} | {result['excess_return']:.2f} |",
        f"| 年化收益 (%) | {m['annualized_return_pct']:.2f} | {bm['annualized_return_pct']:.2f} | {m['annualized_return_pct'] - bm['annualized_return_pct']:.2f} |",
        f"| 夏普比率 | {m['sharpe_ratio']:.3f} | {bm['sharpe_ratio']:.3f} | {m['sharpe_ratio'] - bm['sharpe_ratio']:.3f} |",
        f"| 最大回撤 (%) | {m['max_drawdown_pct']:.2f} | {bm['max_drawdown_pct']:.2f} | {m['max_drawdown_pct'] - bm['max_drawdown_pct']:.2f} |",
        f"| 年化波动率 (%) | {m['annualized_volatility_pct']:.2f} | {bm['annualized_volatility_pct']:.2f} | {m['annualized_volatility_pct'] - bm['annualized_volatility_pct']:.2f} |",
        "",
        "## 3. Top 3 回撤区间",
    ]
    if result["drawdowns"]:
        for ep in result["drawdowns"]:
            lines.append(
                f"- {ep['start_date']} → {ep['trough_date']}（恢复：{ep['recovery_date'] or '未恢复'}）：{ep['depth_pct']:.2f}%"
            )
    else:
        lines.append("- 暂无回撤区间")
    lines.extend(["", "## 4. Walk-Forward 摘要"])
    if wf["has_walk_forward"]:
        lines.extend(
            [
                f"- 折数：{len(wf['folds'])}；跑赢等权基准胜率：{wf['stability']['win_rate_vs_benchmark'] * 100:.1f}%",
                f"- 样本外总收益：{wf['oos_metrics']['total_return_pct']:.2f}%；等权基准：{wf['oos_benchmark_metrics']['total_return_pct']:.2f}%",
                f"- 平均折间换手：{wf['stability']['avg_fold_turnover']:.4f}",
            ]
        )
    else:
        lines.append(f"- {wf['reason']}")
    lines.extend(
        [
            "",
            "## 5. 压力测试",
            "| 情景 | 预计收益/回撤 (%) | 95% 日 VaR (%) |",
            "| --- | ---: | ---: |",
        ]
    )
    for sc in stress["scenarios"]:
        val = sc.get("estimated_return_pct")
        var95 = sc.get("spike_var_95_daily_pct") or sc.get("var_95_daily_pct")
        lines.append(
            f"| {sc['label']} | {'—' if val is None else f'{val:.2f}'} | {'—' if var95 is None else f'{var95:.2f}'} |"
        )
    lines.extend(["", "---", PORTFOLIO_NOTE, ""])
    return Response(
        "\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/portfolio/rebalance/export.csv")
def portfolio_rebalance_export_csv(
    payload: PortfolioBacktestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the rebalance ledger as a formula-safe UTF-8 (BOM) CSV."""
    _, _, _, result = _aligned_backtest(db, payload)
    headers = ["date", "turnover", "cost_pct", "pre_weights", "target_weights"]
    rows = [
        [
            ev["date"],
            ev["turnover"],
            ev["cost_pct"],
            json.dumps(ev["pre_weights"], ensure_ascii=False),
            json.dumps(ev["target_weights"], ensure_ascii=False),
        ]
        for ev in result["rebalance_events"]
    ]
    return safe_csv_response("portfolio_rebalance_ledger.csv", headers, rows)


# ---- F19/F20: live rebalance trade plan & CSV export ----


class RebalancePositionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    shares: float = Field(ge=0)


class RebalancePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    positions: list[RebalancePositionIn] = Field(default_factory=list)
    cash_balance: float = Field(default=0.0, ge=0)
    target_weights: dict[str, float] | None = None
    allocation_method: str = Field(default="equal_weight")
    lookback_days: int = Field(default=60, ge=2, le=500)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    drift_threshold: float = Field(default=0.02, ge=0, le=1)
    min_trade_amount: float = Field(default=100.0, ge=0)
    lot_size: int = Field(default=1, ge=1, le=10000)
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    shrinkage: float = Field(default=0.1, ge=0, le=1)
    include_risk_comparison: bool = True


def _build_plan(db: Session, payload: RebalancePlanRequest) -> dict[str, Any]:
    from app.domain.rebalance_planner import build_rebalance_plan

    dates, close_matrix, symbols = load_aligned_data(db, payload.symbols)
    returns = [
        [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
        for row in close_matrix
    ]
    hist = [r[-payload.lookback_days :] for r in returns]
    prices = {s: row[-1] for s, row in zip(symbols, close_matrix, strict=True)}
    weights = payload.target_weights
    if weights is None:
        if payload.allocation_method not in ALLOCATION_METHODS:
            raise _error(
                422, "validation_error", f"不支持的权重优化方法: {payload.allocation_method}"
            )
        weights = solve_target_weights(
            symbols,
            hist,
            allocation_method=payload.allocation_method,
            lookback_days=payload.lookback_days,
            max_weight=payload.max_weight,
            shrinkage=payload.shrinkage,
        )
    try:
        plan = build_rebalance_plan(
            [p.model_dump() for p in payload.positions],
            payload.cash_balance,
            weights,
            prices,
            drift_threshold=payload.drift_threshold,
            min_trade_amount=payload.min_trade_amount,
            lot_size=payload.lot_size,
            fee_bps=payload.fee_bps,
            slippage_bps=payload.slippage_bps,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    if payload.include_risk_comparison:
        from app.domain.portfolio_optimizer import compute_covariance_matrix

        cov = compute_covariance_matrix(hist, shrinkage=payload.shrinkage)
        total_equity = plan["summary"]["total_equity_before"]
        cur_w = {
            o["symbol"]: (o["current_value"] / total_equity if total_equity > 0 else 0.0)
            for o in plan["orders"]
        }
        tgt_w = {o["symbol"]: o["target_weight"] for o in plan["orders"]}

        def _vol(w: dict[str, float]) -> float:
            vec = [w.get(s, 0.0) for s in symbols]
            var = sum(
                vec[i] * vec[j] * cov[i][j]
                for i in range(len(symbols))
                for j in range(len(symbols))
            )
            return round((max(var, 0.0) ** 0.5) * (252**0.5) * 100.0, 4)

        before, after = _vol(cur_w), _vol(tgt_w)
        plan["risk_comparison"] = {
            "annualized_vol_before_pct": before,
            "annualized_vol_after_pct": after,
            "change_pct": round(after - before, 4),
        }
    return {**plan, "dates": dates, "symbols": symbols, "notice": PORTFOLIO_NOTE}


@router.post("/portfolio/rebalance/plan/export.csv")
def portfolio_rebalance_plan_export_csv(
    payload: RebalancePlanRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the rebalance trade plan as a formula-safe UTF-8 (BOM) CSV."""
    plan = _build_plan(db, payload)
    headers = [
        "symbol",
        "side",
        "shares",
        "price",
        "current_value",
        "current_weight",
        "target_value",
        "target_weight",
        "drift_pct",
        "estimated_amount",
        "fee",
        "slippage_cost",
        "total_cost",
        "reason",
    ]
    rows = [[o.get(h) for h in headers] for o in plan["orders"]]
    return safe_csv_response("rebalance_trade_plan.csv", headers, rows)


@router.post("/portfolio/rebalance/plan")
def portfolio_rebalance_plan(
    payload: RebalancePlanRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Deterministic rebalance trade plan from current positions (research aid only)."""
    return _build_plan(db, payload)


# ---- F22: correlation matrix & risk parity budget ----


class CorrelationRiskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    window: int = Field(default=120)
    allocation_method: str = Field(default="erc")
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    custom_weights: dict[str, float] | None = None
    shrinkage: float = Field(default=0.1, ge=0, le=1)


@router.post("/portfolio/correlation-risk")
def portfolio_correlation_risk(
    payload: CorrelationRiskRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Cross-asset correlation matrix, ERC/optimized weights and risk contributions."""
    from app.domain.portfolio_optimizer import (
        compute_correlation_matrix,
        compute_covariance_matrix,
        compute_risk_contributions,
        equal_risk_contribution,
    )

    if payload.window not in (30, 60, 120, 250):
        raise _error(422, "validation_error", "window 必须是 30/60/120/250")
    if payload.allocation_method not in (*ALLOCATION_METHODS, "erc"):
        raise _error(422, "validation_error", f"不支持的权重优化方法: {payload.allocation_method}")
    _, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    returns = [
        [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
        for row in close_matrix
    ]
    window = [r[-payload.window :] for r in returns]
    corr = compute_correlation_matrix(window)
    cov = compute_covariance_matrix(window, shrinkage=payload.shrinkage)
    try:
        if payload.allocation_method == "erc":
            weights = equal_risk_contribution(symbols, cov)
        else:
            weights = solve_target_weights(
                symbols,
                window,
                allocation_method=payload.allocation_method,
                lookback_days=payload.window,
                max_weight=payload.max_weight,
                custom=payload.custom_weights,
                shrinkage=payload.shrinkage,
            )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    rc = compute_risk_contributions(symbols, weights, cov)
    vol_daily = rc["portfolio_volatility"]
    weighted_asset_vol = sum(
        weights.get(s, 0.0) * (max(cov[i][i], 0.0) ** 0.5) for i, s in enumerate(symbols)
    )
    return {
        "window": payload.window,
        "symbols": symbols,
        "allocation_method": payload.allocation_method,
        "correlation_matrix": corr,
        "weights": {s: round(weights.get(s, 0.0), 6) for s in symbols},
        "risk_contributions": [
            {
                "symbol": symbols[i],
                "weight": round(weights.get(symbols[i], 0.0), 6),
                "mrc": rc["mrc"][i],
                "rc": rc["rc"][i],
                "rc_pct": rc["rc_pct"].get(symbols[i], 0.0),
            }
            for i in range(len(symbols))
        ],
        "portfolio_volatility": round(vol_daily * (252**0.5) * 100.0, 4),
        "diversification_ratio": round(
            weighted_asset_vol / vol_daily if vol_daily > 1e-12 else 1.0, 4
        ),
        "notice": PORTFOLIO_NOTE,
    }


# ---- F25: 2D parameter sensitivity plateau scan & CSV export ----


class SensitivityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    x_param: str = Field(default="lookback_days")
    x_values: list[Any]
    y_param: str = Field(default="rebalance_freq")
    y_values: list[Any]
    allocation_method: str = Field(default="equal_weight")
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    lookback_days: int = Field(default=60, ge=2, le=500)
    rebalance_freq: str = Field(default="monthly")
    fee_bps: float = Field(default=10.0, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    shrinkage: float = Field(default=0.1, ge=0, le=1)


def _run_sensitivity(db: Session, payload: SensitivityRequest) -> dict[str, Any]:
    from app.domain.sensitivity_scanner import scan_parameter_grid
    from app.services.batch_guards import enforce_batch_limit, enforce_compute_limit

    enforce_batch_limit(payload.x_values, name="x_values", max_items=36)
    enforce_batch_limit(payload.y_values, name="y_values", max_items=36)
    enforce_compute_limit(
        len(payload.x_values) * len(payload.y_values), name="grid_cells", max_items=36
    )
    dates, close_matrix, symbols = load_aligned_data(db, payload.symbols)
    prices = {str(s): row for s, row in zip(symbols, close_matrix, strict=True)}
    base = {
        "symbols": symbols,
        "allocation_method": payload.allocation_method,
        "max_weight": payload.max_weight,
        "lookback_days": payload.lookback_days,
        "rebalance_freq": payload.rebalance_freq,
        "fee_bps": payload.fee_bps,
        "slippage_bps": payload.slippage_bps,
        "shrinkage": payload.shrinkage,
    }
    try:
        return scan_parameter_grid(
            dates,
            prices,
            payload.x_param,
            payload.x_values,
            payload.y_param,
            payload.y_values,
            base,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


@router.post("/portfolio/sensitivity")
def portfolio_sensitivity(
    payload: SensitivityRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """2D parameter plateau scan (read-only, grid <= 36 cells)."""
    return _run_sensitivity(db, payload)


@router.post("/portfolio/sensitivity/export.csv")
def portfolio_sensitivity_export_csv(
    payload: SensitivityRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export 2D sensitivity cells as a formula-safe UTF-8 (BOM) CSV."""
    result = _run_sensitivity(db, payload)
    headers = ["x_value", "y_value", "total_return", "sharpe", "max_drawdown", "robustness_score"]
    rows = [[cell.get(h) for h in headers] for cell in result["cells"]]
    return safe_csv_response("portfolio_sensitivity.csv", headers, rows)


# ---- F27: Black-Litterman view blending ----


class BLViewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern="^(absolute|relative)$")
    symbol: str | None = None
    outperform: str | None = None
    underperform: str | None = None
    expected_return: float = Field(ge=-100.0, le=200.0)  # percent points
    confidence: float = Field(default=0.5, ge=0.05, le=0.99)


class BlackLittermanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    prior_method: str = Field(default="equal_weight")
    risk_aversion: float = Field(default=2.5, gt=0, le=20)
    tau: float = Field(default=0.05, gt=0, le=2)
    views: list[BLViewIn] = Field(default_factory=list)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)


@router.post("/portfolio/black-litterman")
def portfolio_black_litterman(
    payload: BlackLittermanRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Blend absolute/relative subjective views with implied equilibrium returns."""
    from app.domain.black_litterman import (
        BLView,
        compute_black_litterman_posterior,
        compute_implied_equilibrium_returns,
        solve_bl_weights,
    )
    from app.domain.portfolio_optimizer import compute_covariance_matrix
    from app.services.batch_guards import enforce_batch_limit

    if payload.prior_method not in ("equal_weight", "inverse_vol", "erc"):
        raise _error(
            422, "validation_error", "prior_method 仅支持 equal_weight / inverse_vol / erc"
        )
    views_in = enforce_batch_limit(payload.views, name="views", min_items=0, max_items=10)
    _, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    returns = [
        [0.0] + [(row[t] - row[t - 1]) / row[t - 1] for t in range(1, len(row))]
        for row in close_matrix
    ]
    daily_cov = compute_covariance_matrix(returns, shrinkage=0.1)
    annual_cov = [[v * 252 for v in row] for row in daily_cov]
    market_weights = solve_target_weights(
        symbols, returns, allocation_method=payload.prior_method, lookback_days=len(returns[0])
    )
    pi = compute_implied_equilibrium_returns(
        annual_cov, market_weights, risk_aversion=payload.risk_aversion
    )
    views = [
        BLView(
            kind=v.kind,
            expected_return=v.expected_return / 100.0,
            confidence=v.confidence,
            symbol=v.symbol,
            outperform=v.outperform,
            underperform=v.underperform,
        )
        for v in views_in
    ]
    try:
        posterior = compute_black_litterman_posterior(annual_cov, pi, views, tau=payload.tau)
        prior_weights = solve_bl_weights(
            symbols,
            pi,
            annual_cov,
            risk_aversion=payload.risk_aversion,
            max_weight=payload.max_weight,
        )
        posterior_weights = solve_bl_weights(
            symbols,
            posterior["posterior_returns"],
            posterior["posterior_covariance"],
            risk_aversion=payload.risk_aversion,
            max_weight=payload.max_weight,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    w = [posterior_weights.get(s, 0.0) for s in symbols]
    mu = [posterior["posterior_returns"].get(s, 0.0) for s in symbols]
    cov = posterior["posterior_covariance"]
    expected_return = sum(w[i] * mu[i] for i in range(len(symbols))) * 100.0
    variance = max(
        sum(w[i] * w[j] * cov[i][j] for i in range(len(symbols)) for j in range(len(symbols))), 0.0
    )
    return {
        "symbols": symbols,
        "implied_returns": {s: round(pi[s] * 100.0, 4) for s in symbols},
        "posterior_returns": {
            s: round(posterior["posterior_returns"][s] * 100.0, 4) for s in symbols
        },
        "prior_weights": {s: round(prior_weights.get(s, 0.0), 6) for s in symbols},
        "posterior_weights": {s: round(posterior_weights.get(s, 0.0), 6) for s in symbols},
        "weight_deltas": {
            s: round(posterior_weights.get(s, 0.0) - prior_weights.get(s, 0.0), 6) for s in symbols
        },
        "expected_return": round(expected_return, 4),
        "expected_volatility": round((variance**0.5) * 100.0, 4),
        "view_count": len(views),
        "notice": PORTFOLIO_NOTE,
    }


# ---- F28: Monte Carlo fan chart and tail risk ----


class PortfolioMonteCarloRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    allocation_method: str = Field(default="equal_weight")
    rebalance_freq: str = Field(default="monthly")
    lookback_days: int = Field(default=60, ge=2, le=500)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)
    horizon_days: int = Field(default=120, ge=5, le=252)
    num_paths: int = Field(default=500, ge=10, le=1000)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    mode: str = Field(default="bootstrap", pattern="^(bootstrap|normal)$")
    include_sample_paths: bool = True


@router.post("/portfolio/monte-carlo")
def portfolio_monte_carlo(
    payload: PortfolioMonteCarloRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Deterministic Monte Carlo fan chart + VaR/CVaR from portfolio historical returns."""
    from app.domain.monte_carlo import run_portfolio_monte_carlo
    from app.domain.portfolio_backtest import run_portfolio_rebalance_backtest
    from app.services.batch_guards import enforce_compute_limit

    enforce_compute_limit(payload.num_paths, name="num_paths", max_items=1000)
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    try:
        bt = run_portfolio_rebalance_backtest(
            dates,
            close_matrix,
            symbols,
            rebalance_freq=payload.rebalance_freq,
            allocation_method=payload.allocation_method,
            lookback_days=payload.lookback_days,
            max_weight=payload.max_weight,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    curve = bt["portfolio_curve"]
    daily_returns = [0.0] + [
        (curve[t] - curve[t - 1]) / curve[t - 1] for t in range(1, len(curve)) if curve[t - 1] > 0
    ]
    try:
        sim = run_portfolio_monte_carlo(
            daily_returns[1:],
            horizon_days=payload.horizon_days,
            num_paths=payload.num_paths,
            seed=payload.seed,
            mode=payload.mode,
            include_sample_paths=payload.include_sample_paths,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return {
        **sim,
        "symbols": symbols,
        "portfolio_metrics": bt["metrics"],
        "notice": PORTFOLIO_NOTE + " " + sim["notice"],
    }


# ---- F29: multi-portfolio comparison arena ----


class ArenaStrategyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="策略", max_length=40)
    allocation_method: str = Field(default="equal_weight")
    rebalance_freq: str = Field(default="monthly")
    lookback_days: int = Field(default=60, ge=2, le=500)
    max_weight: float = Field(default=1.0, ge=0.05, le=1.0)


class PortfolioCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[int]
    start_date: date | None = None
    end_date: date | None = None
    strategies: list[ArenaStrategyIn]


@router.post("/portfolio/compare")
def portfolio_compare(
    payload: PortfolioCompareRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict[str, Any]:
    """Compare 2~4 portfolio strategies under identical dates and normalized equity."""
    from app.domain.portfolio_backtest import compare_portfolio_strategies
    from app.services.batch_guards import enforce_batch_limit

    strategies = enforce_batch_limit(
        payload.strategies, name="strategies", min_items=2, max_items=4
    )
    dates, close_matrix, symbols = load_aligned_data(
        db, payload.symbols, payload.start_date, payload.end_date
    )
    prices = {str(s): row for s, row in zip(symbols, close_matrix, strict=True)}
    try:
        return compare_portfolio_strategies(dates, prices, [s.model_dump() for s in strategies])
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
