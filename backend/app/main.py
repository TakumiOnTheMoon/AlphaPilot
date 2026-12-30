"""FastAPI application entrypoint (modular monolith, Phase A)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.ai import router as ai_router
from app.api.alert_rules import router as alert_rules_router
from app.api.alerts import router as alerts_router
from app.api.alerts_dry_run import router as alerts_dry_run_router
from app.api.auth import router as auth_router
from app.api.auth_mfa import router as auth_mfa_router
from app.api.auth_passkey import router as auth_passkey_router
from app.api.auth_sessions import router as auth_sessions_router
from app.api.auth_users import router as auth_users_router
from app.api.backtest import router as backtest_router
from app.api.chart import router as chart_router
from app.api.correlation import router as correlation_router
from app.api.digest import router as digest_router
from app.api.export import router as export_router
from app.api.factors import router as factors_router
from app.api.journal import router as journal_router
from app.api.ledger import router as ledger_router
from app.api.notifications import router as notifications_router
from app.api.portfolio import router as portfolio_router
from app.api.portfolio_accounts import router as portfolio_accounts_router
from app.api.portfolio_risk import router as portfolio_risk_router
from app.api.portfolio_studio import router as portfolio_studio_router
from app.api.quotes import router as quotes_router
from app.api.reconciliation import router as reconciliation_router
from app.api.regime import router as regime_router
from app.api.reports import router as reports_router
from app.api.research import router as research_router
from app.api.research_quality import router as research_quality_router
from app.api.research_risk import router as research_risk_router
from app.api.routes import router as system_router
from app.api.screener import router as screener_router
from app.api.system_diagnostics import router as system_diagnostics_router
from app.api.system_health import router as system_health_router
from app.api.system_sync import router as sync_router
from app.api.user_settings import router as user_settings_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, get_logger
from app.services.realtime_quotes import direct_poll_loop
from app.worker.scheduler import SchedulerBoundary

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Start the single APScheduler boundary only when explicitly enabled (ADR-0007)."""
    settings = get_settings()
    # Phase X: activate the PostgreSQL cooldown store when configured (default stays in-memory).
    if getattr(settings, "alert_cooldown_backend", "memory") == "db":
        from app.services.quote_abstractions import configure_cooldown_backend

        configure_cooldown_backend(settings)
        logger.info("alert cooldown backend = db (PostgreSQL)")
    boundary: SchedulerBoundary | None = None
    direct_task: asyncio.Task[None] | None = None
    if settings.scheduler_enabled or settings.auto_sync_enabled:
        boundary = SchedulerBoundary()
        if not boundary.start():
            logger.warning("scheduler not started (leader lock held by another instance)")
            boundary = None
    if settings.realtime_quotes_mode == "direct":
        direct_task = asyncio.create_task(direct_poll_loop())
        logger.info(
            "direct realtime quote poller started (interval=%ss)",
            settings.realtime_poll_interval_seconds,
        )
    try:
        yield
    finally:
        if direct_task is not None:
            direct_task.cancel()
            try:
                await direct_task
            except asyncio.CancelledError:
                pass
        if boundary is not None:
            boundary.shutdown()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    logger = get_logger(__name__)
    logger.info(
        "market data provider mode: %s (%s; scheduled sync %s)",
        settings.market_data_provider,
        "deterministic mock"
        if settings.is_mock_provider
        else "AKShare personal research / non-commercial",
        "enabled" if settings.akshare_sync_active else "disabled",
    )
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "https://alpha.takumionthemoon.top",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _slow_request_middleware(request: Request, call_next: Any) -> Any:
        # A04: optional in-process rate limiting for heavy endpoints (default off).
        from fastapi import HTTPException
        from starlette.responses import JSONResponse

        from app.services.rate_limit import check_rate_limit

        try:
            check_rate_limit(request)
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content=exc.detail,
                headers=exc.headers,
            )
        # Phase Y: optional slow-request logging (disabled by default = zero overhead).
        import time as _time

        start = _time.perf_counter()
        response = await call_next(request)
        from app.services.cache_headers import apply_cache_headers

        apply_cache_headers(response, method=request.method, path=request.url.path)
        threshold = int(get_settings().request_log_slow_ms)
        if threshold > 0:
            duration_ms = (_time.perf_counter() - start) * 1000.0
            if duration_ms >= threshold:
                from app.services.diagnostics import record_slow_request

                record_slow_request(request.url.path, request.method, duration_ms)
        return response

    app.include_router(system_router)
    app.include_router(system_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(auth_mfa_router, prefix=settings.api_prefix)
    app.include_router(auth_passkey_router, prefix=settings.api_prefix)
    app.include_router(auth_sessions_router, prefix=settings.api_prefix)
    app.include_router(auth_users_router, prefix=settings.api_prefix)
    app.include_router(research_router, prefix=settings.api_prefix)
    app.include_router(regime_router, prefix=settings.api_prefix)
    app.include_router(reports_router, prefix=settings.api_prefix)
    app.include_router(user_settings_router, prefix=settings.api_prefix)
    app.include_router(research_risk_router, prefix=settings.api_prefix)
    app.include_router(research_quality_router, prefix=settings.api_prefix)
    app.include_router(chart_router, prefix=settings.api_prefix)
    app.include_router(digest_router, prefix=settings.api_prefix)
    app.include_router(export_router, prefix=settings.api_prefix)
    app.include_router(factors_router, prefix=settings.api_prefix)
    app.include_router(screener_router, prefix=settings.api_prefix)
    app.include_router(correlation_router, prefix=settings.api_prefix)
    app.include_router(ledger_router, prefix=settings.api_prefix)
    app.include_router(portfolio_router, prefix=settings.api_prefix)
    app.include_router(portfolio_studio_router, prefix=settings.api_prefix)
    app.include_router(notifications_router, prefix=settings.api_prefix)
    app.include_router(portfolio_accounts_router, prefix=settings.api_prefix)
    app.include_router(portfolio_risk_router, prefix=settings.api_prefix)
    app.include_router(reconciliation_router, prefix=settings.api_prefix)
    app.include_router(journal_router, prefix=settings.api_prefix)
    app.include_router(ai_router, prefix=settings.api_prefix)
    app.include_router(alerts_router, prefix=settings.api_prefix)
    app.include_router(alerts_dry_run_router, prefix=settings.api_prefix)
    app.include_router(alert_rules_router, prefix=settings.api_prefix)
    app.include_router(backtest_router, prefix=settings.api_prefix)
    app.include_router(sync_router, prefix=settings.api_prefix)
    app.include_router(system_health_router, prefix=settings.api_prefix)
    app.include_router(system_diagnostics_router, prefix=settings.api_prefix)
    app.include_router(quotes_router, prefix=settings.api_prefix)

    @app.exception_handler(AppError)
    async def _app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": None}},
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
        # Safe error response: do not leak internals.
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "internal server error"}},
        )

    return app


app = create_app()
