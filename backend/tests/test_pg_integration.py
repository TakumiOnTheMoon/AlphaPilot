"""PostgreSQL integration tests (run in CI with a PostgreSQL service container).

Locally skipped when no reachable PostgreSQL is configured. Never uses SQLite.
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.integration

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        engine = create_engine(DATABASE_URL)
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]


def test_migrations_schema_present():
    """After `alembic upgrade head`, all tables exist."""
    from sqlalchemy import inspect

    from app.db.session import get_engine

    engine = get_engine()
    tables = set(inspect(engine).get_table_names())
    assert {
        "security_master",
        "trading_calendar",
        "raw_market_data",
        "market_bars",
        "job_runs",
        "watchlists",
        "watchlist_items",
        "alembic_version",
    } <= tables


def test_ingestion_idempotency():
    from app.worker.runner import run_job

    key = "pg-test-ingestion-idempotency"

    def op(_run_id: int) -> int:
        return 1

    first = run_job("test", key, op, timeout_seconds=10, max_attempts=1)
    second = run_job("test", key, op, timeout_seconds=10, max_attempts=1)
    assert first.status == "success"
    assert second.status == "skipped"
