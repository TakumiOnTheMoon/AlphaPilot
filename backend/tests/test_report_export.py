"""F11: Markdown backtest research report export."""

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


def test_markdown_report_export_headers_sections_and_utf8():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]

    resp = client.post(
        "/api/v1/backtest/report/export.md",
        json={
            "symbol": sid,
            "execution_mode": "stateful_event",
            "weights": {"MA_CROSS": 1.0, "MOMENTUM": 2.0},
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/markdown")
    assert "charset=utf-8" in resp.headers["content-type"]
    assert "attachment;" in resp.headers["content-disposition"]
    assert resp.headers["cache-control"] == "no-store"
    text = resp.content.decode("utf-8")
    assert "# AlphaPilot 回测研究报告" in text
    assert "## 参数摘要" in text
    assert "## 绩效指标表" in text
    assert "## 最大回撤区间（Top 3）" in text
    assert "## 风险提示" in text
    assert "不构成投资建议" in text
    assert "MA_CROSS" in text and "stateful_event" in text
    assert "### 权重叠加组合" in text

    bad = client.post("/api/v1/backtest/report/export.md", json={})
    assert bad.status_code == 422
