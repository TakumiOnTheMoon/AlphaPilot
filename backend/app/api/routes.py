"""Health and readiness routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, require_auth
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_engine

logger = get_logger(__name__)
router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    """Public liveness: minimal status only (no app/config/version details)."""
    return {"status": "ok"}


@router.get("/ready")
def ready(
    _auth: CurrentUser = Depends(require_auth),
) -> dict:
    """Authenticated readiness: dependencies (DB) reachable."""
    settings = get_settings()
    db_ok = False
    db_error: str | None = None
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        db_ok = True
    except Exception as exc:  # noqa: BLE001
        db_error = str(exc)
        logger.warning("readiness check failed: %s", db_error)
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "database_type": "postgresql" if settings.is_postgres else "other",
        "database_reachable": db_ok,
        "database_error": db_error,
    }


# ---- A05: standardized liveness / readiness probes ----


@router.get("/health/live")
def health_live() -> dict:
    """Pure process-level liveness probe (no database access, always fast)."""
    return {"status": "ok"}


@router.get("/health/ready")
def health_ready(
    _auth: CurrentUser = Depends(require_auth),
) -> JSONResponse:
    """Readiness probe: lightweight SELECT 1 + Alembic revision; 503 on DB failure."""
    try:
        with get_engine().connect() as conn:
            conn.exec_driver_sql("SELECT 1")
            rev = conn.exec_driver_sql("SELECT version_num FROM alembic_version LIMIT 1").scalar()
    except Exception as exc:  # noqa: BLE001 - never leak DSN or stack trace
        logger.warning("readiness probe failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "code": "DB_UNAVAILABLE",
                "detail": "database unavailable",
            },
        )
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "code": "READY",
            "alembic_revision": str(rev) if rev else None,
        },
    )
