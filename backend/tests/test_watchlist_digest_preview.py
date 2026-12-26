"""F13: zero-side-effect daily watchlist digest preview."""

from __future__ import annotations

import os

import pytest

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        with create_engine(DATABASE_URL).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_build_digest_preview_filter_and_degradation():
    from app.domain.watchlist_digest import build_watchlist_digest_preview

    result = build_watchlist_digest_preview(
        ["600000", "000001"],
        [
            {"symbol": "600000", "long_count": 4},
            {"symbol": "000001", "long_count": 2},
        ],
        [
            {"symbol": "600000", "delta": {"sharpe": 0.2}, "score": 0.2},
            {"symbol": "000001", "delta": {"sharpe": -0.8}, "score": 0.8},
        ],
        None,
    )
    assert [r["symbol"] for r in result.resonance] == ["600000"]
    assert [c["symbol"] for c in result.snapshot_changes] == ["000001", "600000"]
    assert result.quality_audit["has_audit"] is False
    assert "多头共振" in result.markdown_summary
    assert "不构成投资建议" in result.markdown_summary

    empty = build_watchlist_digest_preview([], [], [])
    assert empty.resonance == []
    assert empty.snapshot_changes == []
    assert "暂无" in empty.markdown_summary


def test_digest_preview_api_zero_side_effects():
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app.db.models import AlertEvent, DailyDigest, SystemRuntimeEvent
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]

    def _counts():
        with session_scope() as session:
            return (
                session.scalar(select(func.count()).select_from(SystemRuntimeEvent)) or 0,
                session.scalar(select(func.count()).select_from(DailyDigest)) or 0,
                session.scalar(select(func.count()).select_from(AlertEvent)) or 0,
            )

    before = _counts()
    resp = client.post("/api/v1/research/digest/preview", json={"symbols": ids})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["symbols"]
    assert isinstance(body["resonance"], list)
    assert isinstance(body["snapshot_changes"], list)
    assert "AlphaPilot 自选股每日巡检摘要" in body["markdown_summary"]
    assert "不构成投资建议" in body["notice"]
    assert _counts() == before  # zero database writes / no notifications

    # Also works with no snapshots / no audit event; tag filter resolves gracefully.
    tag_resp = client.post("/api/v1/research/digest/preview", json={"tag": "no-such-tag"})
    assert tag_resp.status_code == 200
    assert tag_resp.json()["resonance"] == []
