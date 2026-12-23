"""Phase G REST API: whitelisted strategies and deterministic simulation runs.

Read-only market bars in, simulation results out — NEVER writes `ledger_transactions`
and NEVER triggers broker orders.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.backtest_schemas import BacktestRunCreate, BacktestRunOut, StrategyOut
from app.api.deps import get_db
from app.core.config import get_settings
from app.db.models import BacktestRun, MarketBar, SecurityMaster
from app.domain.backtest import (
    SIMULATION_NOTICE,
    STRATEGY_SCHEMAS,
    BacktestBar,
    run_backtest,
    validate_backtest_params,
)

router = APIRouter(tags=["backtest"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _run_out(run: BacktestRun, sec: SecurityMaster) -> BacktestRunOut:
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
    )


@router.get("/backtest/strategies", response_model=list[StrategyOut])
def list_strategies() -> list[StrategyOut]:
    return [
        StrategyOut(name=name, description=spec["description"], parameters=spec["parameters"])
        for name, spec in STRATEGY_SCHEMAS.items()
    ]


@router.post("/backtest/runs", response_model=BacktestRunOut, status_code=201)
def create_backtest_run(
    payload: BacktestRunCreate, db: Session = Depends(get_db)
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

    stmt = (
        select(MarketBar)
        .where(
            MarketBar.security_id == payload.security_id,
            MarketBar.adjust_type == "none",
            MarketBar.is_conflict.is_(False),
            MarketBar.disclosed_at.is_not(None),
        )
        .order_by(MarketBar.trade_date, MarketBar.id)
    )
    if payload.start_date:
        stmt = stmt.where(MarketBar.trade_date >= payload.start_date)
    if payload.end_date:
        stmt = stmt.where(MarketBar.trade_date <= payload.end_date)
    rows = db.execute(stmt).scalars().all()
    bars = [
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
        for b in rows
    ]
    result = run_backtest(
        bars,
        strategy=payload.strategy.value,
        params=params,
        initial_cash=payload.initial_cash,
        fee_rate=payload.fee_rate,
        slippage_bps=payload.slippage_bps,
        start=payload.start_date,
        end=payload.end_date,
        data_source=get_settings().market_data_provider,
    )
    m = result.metrics
    run = BacktestRun(
        strategy_name=result.strategy,
        params=result.params,
        security_id=sec.security_id,
        start_date=m.start_date or payload.start_date or date.min,
        end_date=m.end_date or payload.end_date or date.min,
        initial_cash=payload.initial_cash,
        fee_rate=payload.fee_rate,
        slippage_bps=payload.slippage_bps,
        metrics=asdict(m) | {"start_date": str(m.start_date), "end_date": str(m.end_date)},
        equity_curve=result.equity_curve,
        trades=[
            asdict(t) | {"signal_date": str(t.signal_date), "fill_date": str(t.fill_date)}
            for t in result.trades
        ],
        data_source=result.data_source,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return _run_out(run, sec)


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
) -> list[BacktestRunOut]:
    return _list_runs(
        db, security_id=security_id, strategy_name=strategy_name, limit=limit, offset=offset
    )


@router.get("/backtest/runs/{run_id}", response_model=BacktestRunOut)
def get_backtest_run(run_id: int, db: Session = Depends(get_db)) -> BacktestRunOut:
    pair = db.execute(
        select(BacktestRun, SecurityMaster)
        .join(SecurityMaster, BacktestRun.security_id == SecurityMaster.security_id)
        .where(BacktestRun.id == run_id)
    ).first()
    if pair is None:
        raise _error(404, "not_found", f"backtest run {run_id} not found")
    run, sec = pair
    return _run_out(run, sec)
