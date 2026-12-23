"""FastAPI application entrypoint (modular monolith, Phase A)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.ai import router as ai_router
from app.api.alerts import router as alerts_router
from app.api.backtest import router as backtest_router
from app.api.ledger import router as ledger_router
from app.api.research import router as research_router
from app.api.routes import router as system_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, get_logger


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    logger = get_logger(__name__)
    logger.info(
        "market data provider mode: %s (%s)",
        settings.market_data_provider,
        "deterministic mock"
        if settings.is_mock_provider
        else "AKShare personal research / non-commercial",
    )
    app = FastAPI(title=settings.app_name, version="0.1.0")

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

    app.include_router(system_router)
    app.include_router(system_router, prefix=settings.api_prefix)
    app.include_router(research_router, prefix=settings.api_prefix)
    app.include_router(ledger_router, prefix=settings.api_prefix)
    app.include_router(ai_router, prefix=settings.api_prefix)
    app.include_router(alerts_router, prefix=settings.api_prefix)
    app.include_router(backtest_router, prefix=settings.api_prefix)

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
