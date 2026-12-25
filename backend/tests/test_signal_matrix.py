"""F07: multi-symbol 5-strategy signal matrix & CSV export."""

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


def _bars(count: int, *, trend: float = 0.5):
    from datetime import date, timedelta

    from app.domain.latest_signals import SignalBar

    base = date(2026, 1, 1)
    return [
        SignalBar(
            trade_date=(base + timedelta(days=i)).isoformat(),
            close=round(100.0 + trend * i, 2),
            high=round(101.0 + trend * i, 2),
            low=round(99.0 + trend * i, 2),
        )
        for i in range(count)
    ]


def test_compute_signal_matrix_resonance_and_modes():
    from app.domain.latest_signals import SIGNAL_ORDER, SignalMatrixInput, compute_signal_matrix

    entries = [
        SignalMatrixInput(symbol="1", bars=_bars(40), code="600000", name="Strong"),
        SignalMatrixInput(symbol="2", bars=_bars(5), code="000001", name="Sparse"),
    ]
    for mode in ("stateless", "stateful_event"):
        result = compute_signal_matrix(entries, execution_mode=mode)
        assert result.execution_mode == mode
        assert result.total_symbols == 2
        assert [r.symbol for r in result.items] == ["1", "2"]
        assert result.items[0].long_count >= result.items[1].long_count
        assert (
            result.items[0].long_count
            + result.items[0].flat_count
            + result.items[0].insufficient_count
            == 5
        )
        assert result.items[1].insufficient_count == 5
        assert len(result.items[0].signals) == len(SIGNAL_ORDER) == 5
        assert [s.strategy for s in result.items[0].signals] == list(SIGNAL_ORDER)


def test_signal_matrix_api_and_csv_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 3}).json()["items"]
    ids = [i["security_id"] for i in items]

    resp = client.post(
        "/api/v1/research/signals/matrix",
        json={"symbols": ids, "execution_mode": "stateful_event"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["execution_mode"] == "stateful_event"
    assert body["total_symbols"] == 3
    assert len(body["items"]) == 3
    assert [r["long_count"] for r in body["items"]] == sorted(
        [r["long_count"] for r in body["items"]], reverse=True
    )
    for row in body["items"]:
        assert len(row["signals"]) == 5
        assert row["long_count"] + row["flat_count"] + row["insufficient_count"] == 5

    csv_resp = client.post(
        "/api/v1/research/signals/matrix/export.csv",
        json={"symbols": ids, "execution_mode": "stateful_event"},
    )
    assert csv_resp.status_code == 200, csv_resp.text
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert csv_resp.headers["cache-control"] == "no-store"
    lines = csv_resp.text.lstrip("\ufeff").splitlines()
    assert lines[0] == (
        "symbol,long_count,MA_CROSS,MOMENTUM,bollinger_reversion,turtle_breakout,rsi_reversion"
    )
    assert len(lines) == 4
    assert all(line.split(",")[1].isdigit() for line in lines[1:])
    assert all(
        len(line.split(",")) == 7
        and all(v in ("long", "flat", "insufficient_data") for v in line.split(",")[2:])
        for line in lines[1:]
    )

    # Batch limit guard -> 422 with structured code.
    overflow = client.post("/api/v1/research/signals/matrix", json={"symbols": list(range(1, 32))})
    assert overflow.status_code == 422
    assert overflow.json()["detail"]["error"]["code"] == "batch_limit_exceeded"

    # Invalid execution_mode -> 422.
    bad = client.post(
        "/api/v1/research/signals/matrix", json={"symbols": ids, "execution_mode": "unknown"}
    )
    assert bad.status_code == 422


def test_signal_matrix_csv_formula_injection_guard(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api.schemas import SignalMatrixResponse, SignalMatrixRowOut
    from app.main import app

    def _hostile(payload, db):
        return SignalMatrixResponse(
            execution_mode="stateless",
            items=[SignalMatrixRowOut(symbol="=SUM(1+1)", long_count=1)],
            total_symbols=1,
            notice="test",
        )

    monkeypatch.setattr("app.api.research._signal_matrix_response", _hostile)
    client = TestClient(app)
    resp = client.post("/api/v1/research/signals/matrix/export.csv", json={"symbols": [1]})
    assert resp.status_code == 200
    assert "'=SUM(1+1)" in resp.text
