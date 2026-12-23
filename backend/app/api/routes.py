"""Health and readiness routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_engine

logger = get_logger(__name__)
router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    """Liveness: process is up."""
    return {"status": "ok", "app": get_settings().app_name}


@router.get("/ready")
def ready() -> dict:
    """Readiness: dependencies (DB) reachable."""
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
