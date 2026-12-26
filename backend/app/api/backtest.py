"""Phase G REST API: whitelisted strategies and deterministic simulation runs.

Read-only market bars in, simulation results out — NEVER writes `ledger_transactions`
and NEVER triggers broker orders.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.backtest_schemas import (
    BacktestCompareResponse,
    BacktestRunCreate,
    BacktestRunOut,
    BlendAttributionResponse,
    BlendStrategiesRequest,
    BlendStrategiesResponse,
    CompareStrategiesRequest,
    CompareStrategiesResponse,
    CompareStrategyRowOut,
    FanPointOut,
    GridCandidateOut,
    GridSearchRequest,
    GridSearchResponse,
    MonteCarloRequest,
    MonteCarloResponse,
    ParamHeatmapRequest,
    ParamHeatmapResponse,
    PortfolioBacktestRequest,
    PortfolioBacktestResponse,
    PortfolioCombineRequest,
    PortfolioCombineResponse,
    PortfolioMixItem,
    PortfolioMixRequest,
    PortfolioMixResponse,
    PortfolioSymbolOut,
    ReportExportRequest,
    StrategyOut,
    StrategyPresetCreate,
    StrategyPresetOut,
    WalkForwardRequest,
    WalkForwardResponse,
    WalkForwardWindowOut,
)
from app.api.deps import CurrentUser, get_db, require_auth
from app.core.config import get_settings
from app.db.models import BacktestRun, MarketBar, SecurityMaster, StrategyPreset
from app.domain.backtest import (
    DEFAULT_RISK_FREE_RATE,
    MAX_PORTFOLIO_SECURITIES,
    MIN_PORTFOLIO_SECURITIES,
    SIMULATION_NOTICE,
    STRATEGY_SCHEMAS,
    BacktestBar,
    run_backtest,
    run_parameter_grid,
    run_portfolio_backtest,
    validate_backtest_params,
)
from app.domain.backtest_analytics import build_backtest_analytics, equity_returns_pct
from app.domain.backtest_compare import CompareRunInput, build_backtest_comparison
from app.domain.backtest_robustness import run_monte_carlo, run_walk_forward
from app.domain.equity_metrics import extract_drawdown_periods
from app.domain.portfolio_strategy_backtest import (
    CombineRunInput,
    build_parameter_heatmap,
    combine_strategy_runs,
)
from app.domain.strategy_blend import BLEND_NOTICE, run_strategy_blend
from app.domain.strategy_compare import StrategyConfig, compare_strategies_pure
from app.services.batch_guards import enforce_compute_limit
from app.services.csv_export import safe_csv_response

router = APIRouter(tags=["backtest"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _metrics_dict(m: Any) -> dict[str, Any]:
    d = asdict(m)
    d["start_date"] = str(d["start_date"]) if d.get("start_date") else None
    d["end_date"] = str(d["end_date"]) if d.get("end_date") else None
    return d


def _resolve_risk_free_rate(value: float | None) -> float:
    return value if value is not None else get_settings().backtest_risk_free_rate


def _analytics_dict(
    equity_curve: list[dict[str, Any]],
    *,
    risk_free_rate: float,
    trades: list[Any] | None = None,
) -> dict[str, Any]:
    """Compute Phase R-2/S diagnostics on the fly (never persisted to the ledger)."""
    return asdict(
        build_backtest_analytics(equity_curve, risk_free_rate=risk_free_rate, trades=trades)
    )


def _load_bars(
    db: Session, security_id: int, start: date | None, end: date | None
) -> list[BacktestBar]:
    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
        .order_by(MarketBar.trade_date, MarketBar.id)
    )
    if start:
        stmt = stmt.where(MarketBar.trade_date >= start)
    if end:
        stmt = stmt.where(MarketBar.trade_date <= end)
    return [
        BacktestBar(
            id=b.id,
            trade_date=b.trade_date,
            open=b.open,
            high=b.high,
            low=b.low,
            close=b.close,
            volume=b.volume,
            business_time=b.business_time,
            quality_status=b.quality_status,
            is_conflict=b.is_conflict,
            disclosed_at=b.disclosed_at,
            source=b.source,
            source_version=b.source_version,
            revision=b.revision,
        )
        for b in db.execute(stmt).scalars().all()
    ]


def _persist_run(
    db: Session,
    sec: SecurityMaster,
    result: Any,
    *,
    initial_cash: float,
    fee_rate: float,
    slippage_bps: float,
    benchmark_security_id: int | None = None,
    fallback_start: date | None = None,
    fallback_end: date | None = None,
) -> BacktestRun:
    m = result.metrics
    run = BacktestRun(
        strategy_name=result.strategy,
        params=result.params,
        security_id=sec.security_id,
        start_date=m.start_date or fallback_start or date.min,
        end_date=m.end_date or fallback_end or date.min,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        slippage_bps=slippage_bps,
        metrics=_metrics_dict(m),
        equity_curve=result.equity_curve,
        trades=[
            asdict(t) | {"signal_date": str(t.signal_date), "fill_date": str(t.fill_date)}
            for t in result.trades
        ],
        data_source=result.data_source,
        market_rules=result.market_rules,
        fee_model=result.fee_model,
        benchmark_security_id=benchmark_security_id,
        benchmark_metrics=asdict(result.benchmark) | {"curve": []} if result.benchmark else {},
        benchmark_curve=result.benchmark.curve if result.benchmark else [],
        split_config=result.split_config,
        in_sample_metrics=_metrics_dict(result.in_sample_metrics)
        if result.in_sample_metrics
        else {},
        oos_metrics=_metrics_dict(result.oos_metrics) if result.oos_metrics else {},
        blocked_signals=[
            asdict(b) | {"signal_date": str(b.signal_date), "fill_date": str(b.fill_date)}
            for b in result.blocked_signals
        ],
    )
    db.add(run)
    db.flush()
    return run


def _run_out(run: BacktestRun, sec: SecurityMaster) -> BacktestRunOut:
    metrics = run.metrics or {}
    risk_free_rate = float(metrics.get("risk_free_rate", DEFAULT_RISK_FREE_RATE))
    return BacktestRunOut(
        id=run.id,
        strategy_name=run.strategy_name,
        params=run.params or {},
        security_id=sec.security_id,
        code=sec.code,
        name=sec.name,
        start_date=run.start_date,
        end_date=run.end_date,
        initial_cash=run.initial_cash,
        fee_rate=run.fee_rate,
        slippage_bps=run.slippage_bps,
        metrics=run.metrics or {},
        equity_curve=run.equity_curve or [],
        trades=run.trades or [],
        data_source=run.data_source,
        notice=SIMULATION_NOTICE,
        captured_at=run.captured_at,
        market_rules=run.market_rules or {},
        fee_model=run.fee_model or {},
        benchmark_security_id=run.benchmark_security_id,
        benchmark_metrics=run.benchmark_metrics or {},
        benchmark_curve=run.benchmark_curve or [],
        split_config=run.split_config or {},
        in_sample_metrics=run.in_sample_metrics or {},
        oos_metrics=run.oos_metrics or {},
        blocked_signals=run.blocked_signals or [],
        analytics=_analytics_dict(
            run.equity_curve or [], risk_free_rate=risk_free_rate, trades=run.trades or []
        ),
    )


@router.get("/backtest/strategies", response_model=list[StrategyOut])
def list_strategies(_auth: CurrentUser = Depends(require_auth)) -> list[StrategyOut]:
    return [
        StrategyOut(
            name=name,
            label=spec.get("label"),
            description=spec["description"],
            parameters=spec["parameters"],
        )
        for name, spec in STRATEGY_SCHEMAS.items()
    ]


def _simulate(
    *,
    payload: Any,
    params: dict[str, Any],
    sec: SecurityMaster,
    bars: list[BacktestBar],
    bench_bars: list[BacktestBar] | None,
) -> Any:
    """Dispatch to stateless (default) or strict stateful_event simulation (Phase Y)."""
    execution_model = getattr(payload, "execution_model", "stateless_target_weight")
    if execution_model == "stateful_event":
        from app.domain.backtest_stateful import run_stateful_backtest

        if bench_bars is not None or payload.benchmark_security_id is not None:
            raise ValueError("严格状态机模式暂不支持基准对比")
        return run_stateful_backtest(
            bars,
            strategy=payload.strategy.value,
            params=params,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate),
            start=payload.start_date,
            end=payload.end_date,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            code=sec.code,
            exchange=sec.exchange,
            security_type=sec.security_type,
            name=sec.name,
        )
    return run_backtest(
        bars,
        strategy=payload.strategy.value,
        params=params,
        initial_cash=payload.initial_cash,
        fee_rate=payload.fee_rate,
        slippage_bps=payload.slippage_bps,
        risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate),
        start=payload.start_date,
        end=payload.end_date,
        data_source=get_settings().market_data_provider,
        market_rules=payload.market_rules,
        fee_model=payload.fee_model,
        benchmark_bars=bench_bars,
        benchmark_security_id=payload.benchmark_security_id,
        split_date=payload.split_date,
        in_sample_ratio=payload.in_sample_ratio,
        code=sec.code,
        exchange=sec.exchange,
        security_type=sec.security_type,
        name=sec.name,
    )


def _execution_payload(result: Any) -> dict[str, Any]:
    """Serialize execution_model + execution_stats + (truncated) simulated_fills for responses."""
    from app.domain.backtest_stateful import MAX_SIMULATED_FILLS_RETURNED

    fills_all = list(getattr(result, "simulated_fills", []) or [])
    truncated = len(fills_all) > MAX_SIMULATED_FILLS_RETURNED
    fills_out = [
        {
            "date": f.date.isoformat(),
            "side": f.side,
            "price": f.price,
            "quantity": f.quantity,
            "reason": f.reason,
            "holding_days": f.holding_days,
            "realized_pnl": f.realized_pnl,
        }
        for f in fills_all[:MAX_SIMULATED_FILLS_RETURNED]
    ]
    stats = getattr(result, "execution_stats", None)
    stats_dict: dict[str, Any] = {}
    if stats is not None:
        stats_dict = {
            "fill_count": stats.fill_count,
            "round_trips": stats.round_trips,
            "avg_holding_days": stats.avg_holding_days,
            "max_consecutive_losses": stats.max_consecutive_losses,
            "profit_factor": stats.profit_factor,
            "expectancy": stats.expectancy,
            "win_rate_pct": stats.win_rate_pct,
            "gross_profit": stats.gross_profit,
            "gross_loss": stats.gross_loss,
        }
    return {
        "execution_model": getattr(result, "execution_model", "stateless_target_weight"),
        "execution_stats": stats_dict,
        "simulated_fills": fills_out,
        "simulated_fills_truncated": truncated,
    }


@router.post("/backtest/runs", response_model=BacktestRunOut, status_code=201)
def create_backtest_run(
    payload: BacktestRunCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BacktestRunOut:
    try:
        params = validate_backtest_params(payload.strategy.value, payload.params)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")

    def _load(security_id: int, start_: date | None, end_: date | None) -> list[BacktestBar]:
        return _load_bars(db, security_id, start_, end_)

    bars = _load(payload.security_id, payload.start_date, payload.end_date)
    bench_bars = None
    if payload.benchmark_security_id is not None:
        if db.get(SecurityMaster, payload.benchmark_security_id) is None:
            raise _error(
                404, "not_found", f"benchmark security {payload.benchmark_security_id} not found"
            )
        bench_bars = _load(payload.benchmark_security_id, payload.start_date, payload.end_date)
    try:
        result = _simulate(
            payload=payload,
            params=params,
            sec=sec,
            bars=bars,
            bench_bars=bench_bars,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    run = _persist_run(
        db,
        sec,
        result,
        initial_cash=payload.initial_cash,
        fee_rate=payload.fee_rate,
        slippage_bps=payload.slippage_bps,
        benchmark_security_id=payload.benchmark_security_id,
        fallback_start=payload.start_date,
        fallback_end=payload.end_date,
    )
    db.commit()
    db.refresh(run)
    out = _run_out(run, sec)
    exec_payload = _execution_payload(result)
    out.execution_model = exec_payload["execution_model"]
    out.execution_stats = exec_payload["execution_stats"]
    out.simulated_fills = exec_payload["simulated_fills"]
    out.simulated_fills_truncated = exec_payload["simulated_fills_truncated"]
    return out


@router.post("/backtest/grid-search", response_model=GridSearchResponse)
def grid_search(
    payload: GridSearchRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> GridSearchResponse:
    """Deterministic parameter grid scan (read-only unless persist=true).

    Ranked strictly by in-sample metrics to avoid overfitting; never writes
    `ledger_transactions` and never exposes trading actions.
    """
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")

    bars = _load_bars(db, payload.security_id, payload.start_date, payload.end_date)
    risk_free_rate = _resolve_risk_free_rate(payload.risk_free_rate)
    if payload.param_grid:
        combinations = 1
        for values in payload.param_grid.values():
            combinations *= max(1, len(values or []))
        enforce_compute_limit(combinations, name="param_grid", max_items=25)
    try:
        result = run_parameter_grid(
            bars,
            strategy=payload.strategy.value,
            param_grid=payload.param_grid,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=risk_free_rate,
            start=payload.start_date,
            end=payload.end_date,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            split_date=payload.split_date,
            in_sample_ratio=payload.in_sample_ratio,
            code=sec.code,
            exchange=sec.exchange,
            security_type=sec.security_type,
            name=sec.name,
            collect_results=payload.persist,
            sort_by=payload.sort_by.value,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    persisted_ids: list[int] = []
    if payload.persist:
        for row in result.rows:
            if row.result is None:  # pragma: no cover - collect_results=True guarantees it
                continue
            run = _persist_run(
                db,
                sec,
                row.result,
                initial_cash=payload.initial_cash,
                fee_rate=payload.fee_rate,
                slippage_bps=payload.slippage_bps,
                fallback_start=payload.start_date,
                fallback_end=payload.end_date,
            )
            db.flush()
            persisted_ids.append(run.id)
        db.commit()

    return GridSearchResponse(
        strategy=result.strategy,
        total_combinations=result.total_combinations,
        evaluated=result.evaluated,
        skipped_invalid=result.skipped_invalid,
        max_combinations=result.max_combinations,
        sort_by=result.sort_by,
        risk_free_rate=result.risk_free_rate,
        split_config=result.split_config,
        market_rules=result.market_rules,
        fee_model=result.fee_model,
        rows=[
            GridCandidateOut(
                rank=row.rank,
                params=row.params,
                in_sample_metrics=_metrics_dict(row.in_sample_metrics),
                oos_metrics=_metrics_dict(row.oos_metrics),
                oos_degradation=row.oos_degradation,
            )
            for row in result.rows
        ],
        notice=result.notice,
        persisted_run_ids=persisted_ids,
    )


def _list_runs(
    db: Session,
    *,
    security_id: int | None = None,
    strategy_name: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[BacktestRunOut]:
    stmt = select(BacktestRun, SecurityMaster).join(
        SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id
    )
    if security_id is not None:
        stmt = stmt.where(BacktestRun.security_id == security_id)
    if strategy_name is not None:
        stmt = stmt.where(BacktestRun.strategy_name == strategy_name)
    rows = db.execute(stmt.order_by(BacktestRun.id.desc()).limit(limit).offset(offset)).all()
    return [_run_out(run, sec) for run, sec in rows]


@router.get("/backtest/runs", response_model=list[BacktestRunOut])
def list_backtest_runs(
    security_id: int | None = Query(default=None, ge=1),
    strategy_name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[BacktestRunOut]:
    return _list_runs(
        db, security_id=security_id, strategy_name=strategy_name, limit=limit, offset=offset
    )


@router.get("/backtest/runs/compare", response_model=BacktestCompareResponse)
def compare_backtest_runs(
    ids: str = Query(..., description="逗号分隔的回测记录 ID（2~4 条，如 1,2,3）"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BacktestCompareResponse:
    """Compare 2~4 saved backtest runs: aligned normalized curves + metric matrix (read-only)."""
    parts = [part.strip() for part in ids.split(",") if part.strip()]
    try:
        run_ids = [int(part) for part in parts]
    except ValueError as exc:
        raise _error(422, "validation_error", "ids 必须是逗号分隔的整数") from exc
    if not (2 <= len(run_ids) <= 4):
        raise _error(422, "validation_error", "横向对比需要 2~4 条回测记录")
    if len(set(run_ids)) != len(run_ids):
        raise _error(422, "validation_error", "横向对比的回测记录不可重复")
    rows = db.execute(
        select(BacktestRun, SecurityMaster)
        .join(SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id)
        .where(BacktestRun.id.in_(run_ids))
    ).all()
    by_id = {run.id: (run, sec) for run, sec in rows}
    missing = [rid for rid in run_ids if rid not in by_id]
    if missing:
        raise _error(404, "not_found", f"backtest run {missing[0]} not found")
    inputs = [
        CompareRunInput(
            run_id=rid,
            code=by_id[rid][1].code,
            name=by_id[rid][1].name,
            strategy_name=by_id[rid][0].strategy_name,
            params=by_id[rid][0].params or {},
            start_date=by_id[rid][0].start_date.isoformat(),
            end_date=by_id[rid][0].end_date.isoformat(),
            initial_cash=float(by_id[rid][0].initial_cash),
            metrics=by_id[rid][0].metrics or {},
            equity_curve=by_id[rid][0].equity_curve or [],
            trades=by_id[rid][0].trades or [],
        )
        for rid in run_ids
    ]
    try:
        result = build_backtest_comparison(inputs)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return BacktestCompareResponse(**result)


@router.get("/backtest/runs/{run_id}", response_model=BacktestRunOut)
def get_backtest_run(
    run_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BacktestRunOut:
    pair = db.execute(
        select(BacktestRun, SecurityMaster)
        .join(SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id)
        .where(BacktestRun.id == run_id)
    ).first()
    if pair is None:
        raise _error(404, "not_found", f"backtest run {run_id} not found")
    run, sec = pair
    return _run_out(run, sec)


@router.post("/backtest/portfolio-run", response_model=PortfolioBacktestResponse)
def portfolio_backtest(
    payload: PortfolioBacktestRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioBacktestResponse:
    """Equal-weight (default) multi-security deterministic backtest (read-only simulation).

    Never writes `ledger_transactions` and never persists to `backtest_runs`; the result
    is a simulation over historical bars with A-share rules (incl. ST ±5% detection).
    """
    ids = list(dict.fromkeys(payload.security_ids))
    if len(ids) < MIN_PORTFOLIO_SECURITIES or len(ids) > MAX_PORTFOLIO_SECURITIES:
        raise _error(
            422,
            "validation_error",
            f"组合回测标的数量必须在 {MIN_PORTFOLIO_SECURITIES}~{MAX_PORTFOLIO_SECURITIES} 之间（不可重复）",
        )
    securities: dict[int, SecurityMaster] = {}
    for sid in ids:
        sec = db.get(SecurityMaster, sid)
        if sec is None:
            raise _error(404, "not_found", f"security {sid} not found")
        securities[sid] = sec
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    try:
        validate_backtest_params(payload.strategy.value, payload.params)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    bars_by_security = {
        sid: _load_bars(db, sid, payload.start_date, payload.end_date) for sid in ids
    }
    if all(not bars for bars in bars_by_security.values()):
        raise _error(422, "validation_error", "所选标的区间内没有可用行情")
    meta: dict[int, dict[str, str | None]] = {
        sid: {
            "code": sec.code,
            "exchange": sec.exchange,
            "security_type": sec.security_type,
            "name": sec.name,
        }
        for sid, sec in securities.items()
    }
    bench_bars: list[BacktestBar] | None = None
    if payload.benchmark_security_id is not None:
        if db.get(SecurityMaster, payload.benchmark_security_id) is None:
            raise _error(
                404, "not_found", f"benchmark security {payload.benchmark_security_id} not found"
            )
        bench_bars = _load_bars(
            db, payload.benchmark_security_id, payload.start_date, payload.end_date
        )
    try:
        result = run_portfolio_backtest(
            bars_by_security,
            strategy=payload.strategy.value,
            params=payload.params,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate),
            start=payload.start_date,
            end=payload.end_date,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            benchmark_bars=bench_bars,
            benchmark_security_id=payload.benchmark_security_id,
            meta_by_security=meta,
            rebalance_freq=payload.rebalance_freq.value,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    return PortfolioBacktestResponse(
        strategy=result.strategy,
        params=result.params,
        symbols=[PortfolioSymbolOut(**asdict(s)) for s in result.symbols],
        metrics=_metrics_dict(result.metrics),
        equity_curve=result.equity_curve,
        benchmark_security_id=payload.benchmark_security_id,
        benchmark_metrics=(asdict(result.benchmark) | {"curve": []} if result.benchmark else {}),
        benchmark_curve=result.benchmark.curve if result.benchmark else [],
        data_source=result.data_source,
        fee_model=result.fee_model,
        risk_free_rate=result.risk_free_rate,
        rebalance_freq=result.rebalance_freq,
        analytics=_analytics_dict(result.equity_curve, risk_free_rate=result.risk_free_rate),
        notice=SIMULATION_NOTICE,
    )


# ---- Phase P: saved strategy presets (read/write behind require_auth) ----


def _preset_out(preset: StrategyPreset) -> StrategyPresetOut:
    return StrategyPresetOut(
        id=preset.id,
        name=preset.name,
        mode=preset.mode,
        strategy_type=preset.strategy_type,
        params_json=preset.params_json or {},
        symbols_json=preset.symbols_json or [],
        created_at=preset.created_at,
    )


@router.get("/backtest/presets", response_model=list[StrategyPresetOut])
def list_strategy_presets(
    mode: str | None = Query(default=None, pattern="^(single|portfolio)$"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[StrategyPresetOut]:
    """List saved strategy presets (newest first, optionally filtered by mode)."""
    stmt = select(StrategyPreset)
    if mode is not None:
        stmt = stmt.where(StrategyPreset.mode == mode)
    rows = db.execute(stmt.order_by(StrategyPreset.id.desc())).scalars().all()
    return [_preset_out(p) for p in rows]


@router.post("/backtest/presets", response_model=StrategyPresetOut, status_code=201)
def create_strategy_preset(
    payload: StrategyPresetCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> StrategyPresetOut:
    """Save a strategy preset (structured params only; never executes or trades)."""
    try:
        params = validate_backtest_params(payload.strategy_type.value, payload.params_json)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    existing = (
        db.execute(
            select(StrategyPreset).where(
                StrategyPreset.name == payload.name, StrategyPreset.mode == payload.mode
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        raise _error(409, "duplicate_preset", f"预设名称已存在: {payload.name}")
    symbols = [int(s) for s in payload.symbols_json]
    if symbols:
        found = set(
            db.execute(
                select(SecurityMaster.security_id).where(SecurityMaster.security_id.in_(symbols))
            )
            .scalars()
            .all()
        )
        missing = [s for s in symbols if s not in found]
        if missing:
            raise _error(404, "not_found", f"security not found: {missing[0]}")
    preset = StrategyPreset(
        name=payload.name,
        mode=payload.mode,
        strategy_type=payload.strategy_type.value,
        params_json=params,
        symbols_json=symbols,
    )
    db.add(preset)
    db.commit()
    db.refresh(preset)
    return _preset_out(preset)


@router.delete("/backtest/presets/{preset_id}")
def delete_strategy_preset(
    preset_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict:
    """Delete a saved preset (presets are configuration, not ledger facts)."""
    preset = db.get(StrategyPreset, preset_id)
    if preset is None:
        raise _error(404, "not_found", f"preset {preset_id} not found")
    db.delete(preset)
    db.commit()
    return {"deleted": True, "id": preset_id}


# ---- Phase S: Walk-Forward + Monte Carlo robustness (read-only) ----


@router.post("/backtest/walk-forward", response_model=WalkForwardResponse)
def walk_forward(
    payload: WalkForwardRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> WalkForwardResponse:
    """Rolling walk-forward validation: IS grid selection + OOS test, read-only simulation."""
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    bars = _load_bars(db, payload.security_id, payload.start_date, payload.end_date)
    if not bars:
        raise _error(422, "validation_error", "所选标的区间内没有可用行情")
    try:
        result = run_walk_forward(
            bars,
            strategy=payload.strategy.value,
            param_grid=payload.param_grid,
            train_days=payload.train_days,
            test_days=payload.test_days,
            step_days=payload.step_days,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate),
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            code=sec.code,
            exchange=sec.exchange,
            security_type=sec.security_type,
            name=sec.name,
            sort_by=payload.sort_by.value,
            max_combinations=payload.max_combinations,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return WalkForwardResponse(
        strategy=result.strategy,
        train_days=result.train_days,
        test_days=result.test_days,
        step_days=result.step_days,
        sort_by=result.sort_by,
        window_count=result.window_count,
        windows=[
            WalkForwardWindowOut(
                window_index=w.window_index,
                train_start=w.train_start,
                train_end=w.train_end,
                test_start=w.test_start,
                test_end=w.test_end,
                best_params=w.best_params,
                in_sample_metrics=_metrics_dict(w.in_sample_metrics),
                oos_metrics=_metrics_dict(w.oos_metrics),
                oos_degradation_pct=w.oos_degradation_pct,
                is_candidates_evaluated=w.is_candidates_evaluated,
                is_skipped_invalid=w.is_skipped_invalid,
            )
            for w in result.windows
        ],
        oos_equity_curve=result.oos_equity_curve,
        oos_metrics=result.oos_metrics,
        avg_is_return_pct=result.avg_is_return_pct,
        avg_oos_return_pct=result.avg_oos_return_pct,
        avg_is_sharpe=result.avg_is_sharpe,
        avg_oos_sharpe=result.avg_oos_sharpe,
        avg_degradation_pct=result.avg_degradation_pct,
        avg_degradation_rate_pct=result.avg_degradation_rate_pct,
        market_rules=result.market_rules,
        fee_model=result.fee_model,
        risk_free_rate=result.risk_free_rate,
        notice=result.notice,
    )


@router.post("/backtest/monte-carlo", response_model=MonteCarloResponse)
def monte_carlo(
    payload: MonteCarloRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> MonteCarloResponse:
    """Fixed-seed bootstrap stress test from an equity curve, returns or a saved run (read-only)."""
    source = "returns"
    run_id: int | None = None
    initial_equity = payload.initial_equity
    returns: list[float]
    if payload.run_id is not None:
        run = db.get(BacktestRun, payload.run_id)
        if run is None:
            raise _error(404, "not_found", f"backtest run {payload.run_id} not found")
        run_id = run.id
        source = "run"
        initial_equity = float(run.initial_cash or payload.initial_equity)
        returns = equity_returns_pct(run.equity_curve or [])
    elif payload.equity_curve is not None:
        source = "equity_curve"
        returns = equity_returns_pct(payload.equity_curve)
    else:
        returns = list(payload.returns or [])
    if not returns:
        raise _error(
            422, "validation_error", "无可用日收益序列（请提供足够长度的回测记录/净值/收益）"
        )
    try:
        result = run_monte_carlo(
            returns,
            initial_equity=initial_equity,
            n_paths=payload.n_paths,
            seed=payload.seed,
            horizon=payload.horizon,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return MonteCarloResponse(
        n_paths=result.n_paths,
        seed=result.seed,
        sample_size=result.sample_size,
        horizon=result.horizon,
        initial_equity=result.initial_equity,
        percentiles=result.percentiles,
        fan_curve=[FanPointOut(**asdict(p)) for p in result.fan_curve],
        terminal_percentiles=result.terminal_percentiles,
        max_drawdown_percentiles=result.max_drawdown_percentiles,
        extreme_max_drawdown_pct=result.extreme_max_drawdown_pct,
        tail_survival_probability=result.tail_survival_probability,
        loss_probability=result.loss_probability,
        source=source,
        run_id=run_id,
        notice=result.notice,
    )


# ---- Phase U Stage 4: saved strategy combination + parameter heatmap (read-only) ----


@router.post("/backtest/portfolio-combine", response_model=PortfolioCombineResponse)
def portfolio_combine(
    payload: PortfolioCombineRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioCombineResponse:
    """Weighted combination of 2~5 saved backtest runs (common-date aligned)."""
    ids = [item.run_id for item in payload.items]
    if len(set(ids)) != len(ids):
        raise _error(422, "validation_error", "组合合成的回测记录不可重复")
    rows = db.execute(
        select(BacktestRun, SecurityMaster)
        .join(SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id)
        .where(BacktestRun.id.in_(ids))
    ).all()
    by_id = {run.id: (run, sec) for run, sec in rows}
    missing = [rid for rid in ids if rid not in by_id]
    if missing:
        raise _error(404, "not_found", f"backtest run {missing[0]} not found")
    inputs = [
        CombineRunInput(
            run_id=item.run_id,
            code=by_id[item.run_id][1].code,
            name=by_id[item.run_id][1].name,
            strategy_name=by_id[item.run_id][0].strategy_name,
            params=by_id[item.run_id][0].params or {},
            start_date=by_id[item.run_id][0].start_date.isoformat(),
            end_date=by_id[item.run_id][0].end_date.isoformat(),
            initial_cash=float(by_id[item.run_id][0].initial_cash),
            metrics=by_id[item.run_id][0].metrics or {},
            equity_curve=by_id[item.run_id][0].equity_curve or [],
            weight=item.weight,
        )
        for item in payload.items
    ]
    try:
        result = combine_strategy_runs(
            inputs, risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate)
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return PortfolioCombineResponse(**asdict(result))


@router.post("/backtest/param-heatmap", response_model=ParamHeatmapResponse)
def param_heatmap(
    payload: ParamHeatmapRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> ParamHeatmapResponse:
    """Two-parameter grid (2~6 each, <=36 cells) for plateau vs spike diagnosis."""
    enforce_compute_limit(
        len(payload.x_values) * len(payload.y_values), name="heatmap_cells", max_items=36
    )
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    bars = _load_bars(db, payload.security_id, payload.start_date, payload.end_date)
    if not bars:
        raise _error(422, "validation_error", "所选标的区间内没有可用行情")
    try:
        result = build_parameter_heatmap(
            bars,
            strategy=payload.strategy.value,
            x_param=payload.x_param,
            x_values=payload.x_values,
            y_param=payload.y_param,
            y_values=payload.y_values,
            fixed_params=payload.fixed_params,
            metric=payload.metric,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=_resolve_risk_free_rate(payload.risk_free_rate),
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            start=payload.start_date,
            end=payload.end_date,
            code=sec.code,
            exchange=sec.exchange,
            security_type=sec.security_type,
            name=sec.name,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return ParamHeatmapResponse(**result)


# ---- Phase X: multi-strategy comparison on a single symbol ----


def _compare_strategies(payload: CompareStrategiesRequest, db: Session) -> tuple[Any, Any]:
    """Shared compute for the JSON + CSV compare-strategies endpoints."""
    sid = payload.security_id or payload.symbol
    assert sid is not None
    sec = db.get(SecurityMaster, sid)
    if sec is None:
        raise _error(404, "not_found", f"security {sid} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    bars = _load_bars(db, sid, payload.start_date, payload.end_date)
    configs: list[StrategyConfig] | None = None
    if payload.strategies:
        configs = []
        for item in payload.strategies:
            try:
                params = validate_backtest_params(item.strategy.value, item.params)
            except ValueError as exc:
                raise _error(422, "validation_error", str(exc)) from exc
            configs.append(StrategyConfig(strategy=item.strategy.value, params=params))
    risk_free_rate = _resolve_risk_free_rate(payload.risk_free_rate)
    try:
        result = compare_strategies_pure(
            bars,
            configs=configs,
            security_id=sid,
            code=sec.code,
            name=sec.name,
            start=payload.start_date,
            end=payload.end_date,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=risk_free_rate,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            execution_model=payload.execution_mode,
            tolerate_insufficient_data=True,
            sort_by_sharpe=True,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return sec, result


def _compare_response(result: Any, risk_free_rate: float) -> CompareStrategiesResponse:
    return CompareStrategiesResponse(
        security_id=result.security_id,
        code=result.code,
        name=result.name,
        rows=[
            CompareStrategyRowOut(
                strategy=r.strategy,
                label=r.label,
                params=r.params,
                execution_model=r.execution_model,
                caveat=r.caveat,
                status=r.status,
                metrics=r.metrics,
                equity_curve=r.equity_curve,
                trades=r.trades,
            )
            for r in result.rows
        ],
        best_sharpe=result.best_sharpe,
        lowest_drawdown=result.lowest_drawdown,
        best_sharpe_strategy=result.best_sharpe_strategy,
        lowest_drawdown_strategy=result.lowest_drawdown_strategy,
        execution_model=result.execution_model,
        risk_free_rate=risk_free_rate,
        notice=result.note,
    )


@router.post("/backtest/compare-strategies", response_model=CompareStrategiesResponse)
def compare_strategies(
    payload: CompareStrategiesRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CompareStrategiesResponse:
    """Compare all whitelisted strategies on one symbol (read-only simulation)."""
    _sec, result = _compare_strategies(payload, db)
    return _compare_response(result, _resolve_risk_free_rate(payload.risk_free_rate))


@router.post("/backtest/compare-strategies/export.csv")
def compare_strategies_export_csv(
    payload: CompareStrategiesRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export the multi-strategy comparison as a formula-safe UTF-8 (BOM) CSV."""
    sec, result = _compare_strategies(payload, db)
    headers = [
        "strategy",
        "label",
        "execution_model",
        "total_return_pct",
        "annualized_return_pct",
        "sharpe_ratio",
        "calmar_ratio",
        "max_drawdown_pct",
        "win_rate_pct",
        "trade_count",
        "final_cash",
        "bar_count",
        "params",
        "caveat",
        "status",
    ]
    rows = []
    for r in result.rows:
        m = r.metrics
        rows.append(
            [
                r.strategy,
                r.label,
                r.execution_model,
                m.get("total_return_pct"),
                m.get("annualized_return_pct"),
                m.get("sharpe_ratio"),
                m.get("calmar_ratio"),
                m.get("max_drawdown_pct"),
                m.get("win_rate_pct"),
                m.get("trade_count"),
                m.get("final_cash"),
                m.get("bar_count"),
                json.dumps(r.params, ensure_ascii=False, sort_keys=True),
                r.caveat,
                r.status,
            ]
        )
    return safe_csv_response(f"compare_strategies_{sec.code}.csv", headers, rows)


# ---- Phase X Stage 5: multi-strategy weight mixer + correlation matrix ----


def _mix_returns_for_item(item: PortfolioMixItem, db: Session) -> list[float]:
    """Resolve decimal daily returns for a mix item (explicit returns or saved run equity)."""
    if item.returns:
        return [float(r) for r in item.returns]
    if item.run_id is not None:
        run = db.get(BacktestRun, item.run_id)
        if run is None:
            raise _error(404, "not_found", f"backtest run {item.run_id} not found")
        pct_returns = equity_returns_pct(run.equity_curve or [])
        return [r / 100.0 for r in pct_returns]
    raise _error(422, "validation_error", f"item {item.strategy} 需要 returns 或 run_id")


@router.post("/backtest/portfolio-mix", response_model=PortfolioMixResponse)
def portfolio_mix(
    payload: PortfolioMixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> PortfolioMixResponse:
    """Pure simulation: mix sub-strategy daily returns by weights + correlation matrix."""
    from app.domain.portfolio_mix import MixStrategyInput, mix_strategy_returns

    inputs: list[MixStrategyInput] = []
    for item in payload.items:
        returns = _mix_returns_for_item(item, db)
        inputs.append(
            MixStrategyInput(
                strategy=item.strategy,
                label=item.label or item.strategy,
                returns=returns,
                weight=item.weight,
            )
        )
    risk_free_rate = _resolve_risk_free_rate(payload.risk_free_rate)
    try:
        result = mix_strategy_returns(inputs, risk_free_rate=risk_free_rate)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return PortfolioMixResponse(
        weights=result.weights,
        total_return_pct=result.total_return_pct,
        annualized_return_pct=result.annualized_return_pct,
        sharpe_ratio=result.sharpe_ratio,
        max_drawdown_pct=result.max_drawdown_pct,
        bar_count=result.bar_count,
        equity_curve=result.equity_curve,
        correlation_matrix=result.correlation_matrix,
        correlation_labels=result.correlation_labels,
        risk_free_rate=risk_free_rate,
        notice=result.notice,
    )


@router.post("/backtest/portfolio-mix/export.csv")
def portfolio_mix_export_csv(
    payload: PortfolioMixRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Export portfolio-mix weights, core metrics and correlation matrix (BOM + formula-safe)."""
    from app.domain.portfolio_mix import MixStrategyInput, mix_strategy_returns

    inputs: list[MixStrategyInput] = []
    for item in payload.items:
        returns = _mix_returns_for_item(item, db)
        inputs.append(
            MixStrategyInput(
                strategy=item.strategy,
                label=item.label or item.strategy,
                returns=returns,
                weight=item.weight,
            )
        )
    risk_free_rate = _resolve_risk_free_rate(payload.risk_free_rate)
    try:
        result = mix_strategy_returns(inputs, risk_free_rate=risk_free_rate)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    headers = [
        "section",
        "key",
        "value",
        "detail",
    ]
    rows: list[list[Any]] = []
    for name, weight in result.weights.items():
        rows.append(["weight", name, weight, ""])
    for metric, value in (
        ("total_return_pct", result.total_return_pct),
        ("annualized_return_pct", result.annualized_return_pct),
        ("sharpe_ratio", result.sharpe_ratio),
        ("max_drawdown_pct", result.max_drawdown_pct),
        ("bar_count", result.bar_count),
        ("risk_free_rate", risk_free_rate),
    ):
        rows.append(["metric", str(metric), value, ""])
    for row_label in result.correlation_labels:
        for col_label in result.correlation_labels:
            corr_value = result.correlation_matrix.get(row_label, {}).get(col_label)
            rows.append(["correlation", f"{row_label}|{col_label}", corr_value, ""])
    return safe_csv_response("portfolio_mix_report.csv", headers, rows)


# ---- Phase Y: full simulated fills CSV export (stateful_event) ----


@router.post("/backtest/runs/execution-fills.csv")
def export_execution_fills_csv(
    payload: BacktestRunCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Re-run the simulation and export the *full* simulated fills log (no truncation), CSV-safe."""
    if payload.execution_model != "stateful_event":
        raise _error(422, "validation_error", "仅严格状态机模式（stateful_event）可导出成交明细")
    try:
        params = validate_backtest_params(payload.strategy.value, payload.params)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    sec = db.get(SecurityMaster, payload.security_id)
    if sec is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    bars = _load_bars(db, payload.security_id, payload.start_date, payload.end_date)
    try:
        result = _simulate(payload=payload, params=params, sec=sec, bars=bars, bench_bars=None)
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    headers = [
        "date",
        "side",
        "price",
        "quantity",
        "reason",
        "holding_days",
        "realized_pnl",
    ]
    rows = [
        [
            f.date.isoformat(),
            f.side,
            f.price,
            f.quantity,
            f.reason,
            f.holding_days,
            f.realized_pnl,
        ]
        for f in getattr(result, "simulated_fills", []) or []
    ]
    return safe_csv_response(f"execution_fills_{sec.code}.csv", headers, rows)


# ---- F05: parameter heatmap CSV export ----


@router.post("/backtest/heatmap/export.csv")
def heatmap_export_csv(
    payload: ParamHeatmapRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Flatten the 2D parameter grid into a safe CSV (BOM + formula-injection guard)."""
    result = param_heatmap(payload, db)
    headers = ["param_x", "param_y", "sharpe", "total_return", "max_drawdown"]
    rows = [
        [
            cell.get("x"),
            cell.get("y"),
            cell.get("sharpe_ratio"),
            cell.get("total_return_pct"),
            cell.get("max_drawdown_pct"),
        ]
        for cell in result.cells
    ]
    return safe_csv_response(
        f"heatmap_{result.strategy}_{result.x_param}_{result.y_param}.csv", headers, rows
    )


# ---- F10: multi-strategy weighted blend & equity curve comparison ----


@router.post("/backtest/blend-strategies", response_model=BlendStrategiesResponse)
def blend_strategies(
    payload: BlendStrategiesRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BlendStrategiesResponse:
    """Blend weighted default-parameter strategy equity curves on one symbol (read-only)."""
    sid = payload.security_id or payload.symbol
    assert sid is not None
    sec = db.get(SecurityMaster, sid)
    if sec is None:
        raise _error(404, "not_found", f"security {sid} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    bars = _load_bars(db, sid, payload.start_date, payload.end_date)
    try:
        result = run_strategy_blend(
            bars,
            payload.weights,
            execution_mode=payload.execution_mode,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=DEFAULT_RISK_FREE_RATE,
            start=payload.start_date,
            end=payload.end_date,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            code=sec.code,
            name=sec.name,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    return BlendStrategiesResponse(
        symbol=sid,
        execution_model=result.execution_model,
        normalized_weights=result.normalized_weights,
        blended_metrics=result.blended_metrics,
        dates=result.dates,
        blended_curve=result.blended_curve,
        strategy_curves=result.strategy_curves,
        degraded_strategies=result.degraded_strategies,
        notice=BLEND_NOTICE,
    )


# ---- F11: one-click Markdown backtest research report export ----


def _fmt_pct(value: Any) -> str:
    if value is None or not isinstance(value, (int, float)):
        return "--"
    return f"{float(value):.2f}%"


@router.post("/backtest/report/export.md")
def export_backtest_report_md(
    payload: ReportExportRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> Response:
    """Generate a structured Markdown research report (read-only, no-store)."""
    from app.services.batch_guards import enforce_compute_limit

    sid = payload.security_id or payload.symbol
    assert sid is not None
    sec = db.get(SecurityMaster, sid)
    if sec is None:
        raise _error(404, "not_found", f"security {sid} not found")
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise _error(422, "validation_error", "start_date 不能晚于 end_date")
    if payload.weights is not None:
        enforce_compute_limit(len(payload.weights), name="weights", max_items=5)
    bars = _load_bars(db, sid, payload.start_date, payload.end_date)
    risk_free_rate = _resolve_risk_free_rate(None)
    try:
        compare = compare_strategies_pure(
            bars,
            security_id=sid,
            code=sec.code,
            name=sec.name,
            start=payload.start_date,
            end=payload.end_date,
            initial_cash=100000.0,
            risk_free_rate=risk_free_rate,
            data_source=get_settings().market_data_provider,
            execution_model=payload.execution_mode,
            tolerate_insufficient_data=True,
            sort_by_sharpe=True,
        )
        blend = (
            run_strategy_blend(
                bars,
                payload.weights,
                execution_mode=payload.execution_mode,
                risk_free_rate=risk_free_rate,
                start=payload.start_date,
                end=payload.end_date,
                data_source=get_settings().market_data_provider,
                code=sec.code,
                name=sec.name,
            )
            if payload.weights and len(payload.weights) >= 2
            else None
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc

    dates = blend.dates if blend else []
    curve = blend.blended_curve if blend else []
    if not curve:
        for row in compare.rows:
            if row.status == "ok" and row.equity_curve:
                dates = [str(p["date"]) for p in row.equity_curve]
                curve = [float(p["equity"]) for p in row.equity_curve]
                break
    drawdowns = extract_drawdown_periods(dates, curve, top_n=3)

    lines = [
        "# AlphaPilot 回测研究报告",
        "",
        f"> 标的：{sec.code} {sec.name}（security_id={sid}） · 执行口径：`{payload.execution_mode}` · 数据源：`{get_settings().market_data_provider}`",
        "> **用途声明：本报告仅为历史数据研究辅助，不构成投资建议、收益承诺或买卖指令；不接入券商交易，不写入真实账本。**",
        "",
        "## 参数摘要",
        "",
        f"- 区间：{payload.start_date or '全部'} ~ {payload.end_date or '全部'}（共 {len(bars)} 个交易日）",
        "- 默认参数：5 个内置策略（`MA_CROSS` / `MOMENTUM` / `bollinger_reversion` / `turtle_breakout` / `rsi_reversion`）",
        f"- 无风险利率：{risk_free_rate * 100:.2f}% · 最优夏普：`{compare.best_sharpe_strategy or '--'}` · 最低回撤：`{compare.lowest_drawdown_strategy or '--'}`",
        f"- 组合权重：{'、'.join(f'{k}={v}' for k, v in blend.normalized_weights.items()) if blend else '未启用权重叠加'}",
        "",
        "## 绩效指标表",
        "",
        "| 策略 | 状态 | 总收益 | 年化收益 | 夏普 | 最大回撤 | 胜率 | 交易次数 |",
        "|------|------|--------|----------|------|----------|------|----------|",
    ]
    for row in compare.rows:
        m = row.metrics
        lines.append(
            f"| {row.strategy} ({row.label}) | {row.status} | {_fmt_pct(m.get('total_return_pct'))} | "
            f"{_fmt_pct(m.get('annualized_return_pct'))} | {m.get('sharpe_ratio', '--')} | "
            f"{_fmt_pct(m.get('max_drawdown_pct'))} | {_fmt_pct(m.get('win_rate_pct'))} | {m.get('trade_count', '--')} |"
        )
    if blend:
        bm = blend.blended_metrics
        lines += [
            "",
            "### 权重叠加组合",
            "",
            f"- 组合总收益 {_fmt_pct(bm.get('total_return_pct'))} · 年化 {_fmt_pct(bm.get('annualized_return_pct'))} · 夏普 {bm.get('sharpe_ratio')} · 最大回撤 {_fmt_pct(bm.get('max_drawdown_pct'))} · 年化波动率 {_fmt_pct(bm.get('annualized_volatility_pct'))}",
        ]
        if blend.degraded_strategies:
            lines.append(f"- 数据不足已跳过：{', '.join(blend.degraded_strategies)}")
    lines += [
        "",
        "## 最大回撤区间（Top 3）",
        "",
        "| 起始日期 | 谷底日期 | 修复日期 | 回撤深度 | 持续天数 | 修复天数 | 状态 |",
        "|----------|----------|----------|----------|----------|----------|------|",
    ]
    if drawdowns:
        for ep in drawdowns:
            lines.append(
                f"| {ep['start_date']} | {ep['trough_date']} | {ep['recovery_date'] or '--'} | "
                f"{_fmt_pct(ep['depth_pct'])} | {ep['duration_days']} | {ep['recovery_days']} | {ep['status']} |"
            )
    else:
        lines.append("| -- | -- | -- | -- | -- | -- | 无显著回撤或数据不足 |")
    lines += [
        "",
        "## 风险提示",
        "",
        "- 历史模拟基于已入库日线与确定性规则，A 股 T+1 / 涨跌停 / 停牌 / 费用与滑点按既有模型撮合，不能代表未来表现。",
        "- `turtle_breakout` / `rsi_reversion` 在 `stateless_target_weight` 下为无状态近似；如需逐 bar 真实持仓状态请使用 `stateful_event`。",
        "- 请自行核验行情、公告与交易规则，并在券商官方渠道手动下单；本系统不承担任何投资决策责任。",
        "",
    ]
    content = "\n".join(lines)
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="backtest_report.md"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---- F12: portfolio risk attribution & drawdown diagnosis ----


@router.post("/backtest/blend-strategies/attribution", response_model=BlendAttributionResponse)
def blend_strategies_attribution(
    payload: BlendStrategiesRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> BlendAttributionResponse:
    """Top drawdowns, monthly return matrix and weighted strategy return contributions."""
    from app.services.batch_guards import enforce_compute_limit

    sid = payload.security_id or payload.symbol
    assert sid is not None
    sec = db.get(SecurityMaster, sid)
    if sec is None:
        raise _error(404, "not_found", f"security {sid} not found")
    if payload.start_date and payload.end_date:
        if payload.start_date > payload.end_date:
            raise _error(422, "validation_error", "start_date 不能晚于 end_date")
        enforce_compute_limit(
            (payload.end_date - payload.start_date).days, name="date_range_days", max_items=2000
        )
    bars = _load_bars(db, sid, payload.start_date, payload.end_date)
    try:
        blend = run_strategy_blend(
            bars,
            payload.weights,
            execution_mode=payload.execution_mode,
            initial_cash=payload.initial_cash,
            fee_rate=payload.fee_rate,
            slippage_bps=payload.slippage_bps,
            risk_free_rate=DEFAULT_RISK_FREE_RATE,
            start=payload.start_date,
            end=payload.end_date,
            data_source=get_settings().market_data_provider,
            market_rules=payload.market_rules,
            fee_model=payload.fee_model,
            code=sec.code,
            name=sec.name,
        )
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc
    from app.domain.risk_attribution import compute_risk_attribution

    result = compute_risk_attribution(
        blend.dates,
        blend.blended_curve,
        blend.strategy_curves,
        blend.normalized_weights,
        top_n=3,
    )
    return BlendAttributionResponse(
        symbol=sid,
        execution_model=blend.execution_model,
        dates=blend.dates,
        top_drawdowns=result.top_drawdowns,
        monthly={
            "years": result.monthly.years,
            "months": result.monthly.months,
            "matrix": result.monthly.matrix,
            "items": result.monthly.items,
        },
        contributions=result.contributions,
        blended_total_return_pct=result.blended_total_return_pct,
        total_contribution_pct=result.total_contribution_pct,
        notice="组合风险归因：月度收益、Top 3 回撤区间与加权贡献度；仅历史模拟研究辅助，不构成投资建议。",
    )
