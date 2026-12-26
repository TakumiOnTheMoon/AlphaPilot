"""F09: multi-symbol return correlation matrix & CSV export."""

from __future__ import annotations

import os
from datetime import date, timedelta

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


def _returns(scale: float, *, sign: float = 1.0, count: int = 30, offset: int = 0):
    base = date(2026, 1, 1)
    import math

    return {
        base + timedelta(days=offset + i): sign * scale * math.sin(i * 0.7) for i in range(count)
    }


def test_compute_correlation_analysis_positive_negative_and_none():
    from app.domain.correlation import compute_correlation_analysis

    series = {
        "A": _returns(0.01),
        "B": _returns(0.02),
        "C": _returns(0.01, sign=-1.0),
        "FLAT": dict.fromkeys(_returns(0.01), 0.0),
        "SHORT": _returns(0.01, count=5, offset=100),
    }
    result = compute_correlation_analysis(series, min_overlap=20)
    assert result.symbols == ["A", "B", "C", "FLAT", "SHORT"]
    assert all(result.matrix[i][i] == 1.0 for i in range(5))
    assert result.matrix[0][1] == pytest.approx(1.0, abs=1e-3)
    assert result.matrix[0][2] == pytest.approx(-1.0, abs=1e-3)
    assert result.matrix[0][3] is None  # zero variance
    assert result.matrix[0][4] is None  # insufficient overlap
    assert result.overlap_days == 0  # no global intersection due to SHORT
    aligned = compute_correlation_analysis(
        {k: v for k, v in series.items() if k != "SHORT"}, min_overlap=20
    )
    assert aligned.overlap_days == 30
    assert result.summary.avg_pairwise_corr is not None
    assert result.summary.max_pair is not None and result.summary.max_pair["correlation"] > 0.9
    assert result.summary.min_pair is not None and result.summary.min_pair["correlation"] < -0.9


def test_correlation_matrix_api_and_csv_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    assert len(ids) == 3

    resp = client.post(
        "/api/v1/research/correlation/matrix",
        json={"symbols": ids, "lookback_days": 120},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["symbols"]) == 3
    assert len(body["matrix"]) == 3
    assert all(len(row) == 3 for row in body["matrix"])
    assert all(body["matrix"][i][i] == 1.0 for i in range(3))
    assert body["overlap_days"] >= 20
    assert body["summary"]["avg_pairwise_corr"] is not None
    assert body["summary"]["max_pair"] is not None
    assert body["summary"]["min_pair"] is not None

    csv_resp = client.post(
        "/api/v1/research/correlation/matrix/export.csv",
        json={"symbols": ids, "lookback_days": 120},
    )
    assert csv_resp.status_code == 200
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert csv_resp.headers["cache-control"] == "no-store"
    lines = csv_resp.text.lstrip("\ufeff").splitlines()
    assert len(lines) == 4
    assert lines[0].startswith("symbol,")
    assert all(len(line.split(",")) == 4 for line in lines)

    # Guard: single symbol and >20 symbols -> 422 with batch_limit_exceeded.
    single = client.post("/api/v1/research/correlation/matrix", json={"symbols": [ids[0]]})
    assert single.status_code == 422
    assert single.json()["detail"]["error"]["code"] == "batch_limit_exceeded"
    overflow = client.post(
        "/api/v1/research/correlation/matrix", json={"symbols": list(range(1, 22))}
    )
    assert overflow.status_code == 422
    assert overflow.json()["detail"]["error"]["code"] == "batch_limit_exceeded"

    # lookback_days bounds.
    bad_window = client.post(
        "/api/v1/research/correlation/matrix",
        json={"symbols": ids, "lookback_days": 10},
    )
    assert bad_window.status_code == 422


def test_correlation_matrix_csv_formula_injection_guard(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import research
    from app.api.schemas import CorrelationMatrixResponse, CorrelationMatrixSummaryOut
    from app.main import app

    def _hostile(payload, db):
        return CorrelationMatrixResponse(
            symbols=["=SUM(1+1)", "B"],
            matrix=[[1.0, None], [None, 1.0]],
            summary=CorrelationMatrixSummaryOut(overlap_days=0),
            overlap_days=0,
            notice="test",
        )

    monkeypatch.setattr(research, "_correlation_matrix_response", _hostile)
    client = TestClient(app)
    resp = client.post("/api/v1/research/correlation/matrix/export.csv", json={"symbols": [1, 2]})
    assert resp.status_code == 200
    assert "'=SUM(1+1)" in resp.text
