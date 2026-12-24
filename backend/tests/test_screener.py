"""DB-free unit tests for Phase O stock screener domain helpers."""

from __future__ import annotations

from datetime import date

from app.domain.screener import (
    ScreenerCandidate,
    paginate,
    screen_score,
    sort_candidates,
)


def cand(
    sid: int, change: float | None, momentum: float | None = None, close: float | None = 10.0
) -> ScreenerCandidate:
    return ScreenerCandidate(
        security_id=sid,
        code=f"60000{sid}",
        name=f"股票{sid}",
        board_type="MAIN",
        is_st=False,
        industry="银行",
        latest_close=close,
        latest_trade_date=date(2026, 6, 30),
        change_pct=change,
        momentum_pct=momentum,
        ma20=close,
        above_ma20=True if close else None,
        volume=1000.0,
        score=screen_score(change, momentum, True),
        quality_status="ok",
    )


def test_sort_candidates_by_change_desc_and_asc():
    items = [cand(1, 1.5), cand(2, -2.0), cand(3, 4.2), cand(4, None)]
    desc = sort_candidates(items, sort="change_pct", order="desc")
    assert [i.security_id for i in desc] == [3, 1, 2, 4]
    asc = sort_candidates(items, sort="change_pct", order="asc")
    assert [i.security_id for i in asc] == [2, 1, 3, 4]


def test_sort_candidates_by_momentum_and_score():
    items = [cand(1, 1.0, 10.0), cand(2, 1.0, 30.0), cand(3, 1.0, 5.0)]
    by_mom = sort_candidates(items, sort="momentum_pct", order="desc")
    assert [i.security_id for i in by_mom] == [2, 1, 3]
    by_score = sort_candidates(items, sort="score", order="desc")
    assert by_score[0].security_id == 2


def test_sort_candidates_unknown_key_falls_back_to_change_pct():
    items = [cand(1, 1.0), cand(2, 3.0)]
    out = sort_candidates(items, sort="hacked", order="desc")
    assert [i.security_id for i in out] == [2, 1]


def test_paginate_limits_and_offsets():
    items = [cand(i, float(i)) for i in range(1, 6)]
    assert [i.security_id for i in paginate(items, limit=2, offset=0)] == [1, 2]
    assert [i.security_id for i in paginate(items, limit=2, offset=4)] == [5]
    assert paginate(items, limit=2, offset=10) == []
    assert paginate(items, limit=0, offset=0) == []


def test_screen_score_returns_none_without_data():
    assert screen_score(None, None, None) is None
    score = screen_score(2.0, 10.0, True)
    assert score is not None and 0 <= score <= 100
    # Above MA20 scores higher than below for identical change/momentum.
    assert screen_score(1.0, 5.0, True) > screen_score(1.0, 5.0, False)


def test_screener_router_is_registered():
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/market/screener" in paths
    assert "/api/v1/alerts/rules" in paths
