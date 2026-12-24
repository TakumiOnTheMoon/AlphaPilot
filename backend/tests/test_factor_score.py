"""DB-free unit tests for Phase R-1 multi-factor cross-sectional scoring."""

from __future__ import annotations

import math

import pytest

from app.domain.factor_score import (
    DEFAULT_FACTOR_WEIGHTS,
    FACTOR_NAMES,
    NEUTRAL_SCORE,
    FactorInput,
    compute_raw_factors,
    normalize_factor_weights,
    percentile_scores,
    score_factor_universe,
)


def trending_closes(n: int = 61, *, start: float = 10.0, step: float = 0.5) -> list[float]:
    return [start + step * i for i in range(n)]


def test_normalize_factor_weights_defaults_and_custom():
    default = normalize_factor_weights(None)
    assert set(default) == set(FACTOR_NAMES)
    assert all(v == pytest.approx(0.25) for v in default.values())

    custom = normalize_factor_weights({"momentum": 2, "trend": 1, "volume": 1})
    assert custom["momentum"] == pytest.approx(0.5)
    assert custom["trend"] == pytest.approx(0.25)
    assert custom["volume"] == pytest.approx(0.25)
    assert custom["low_volatility"] == pytest.approx(0.0)


def test_normalize_factor_weights_validation():
    with pytest.raises(ValueError, match="不支持"):
        normalize_factor_weights({"hacked": 1})
    with pytest.raises(ValueError, match="负数"):
        normalize_factor_weights({"momentum": -1})
    with pytest.raises(ValueError, match="总和"):
        normalize_factor_weights(dict.fromkeys(FACTOR_NAMES, 0))
    with pytest.raises(ValueError, match="数字"):
        normalize_factor_weights({"momentum": True})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="有限"):
        normalize_factor_weights({"momentum": math.inf})


def test_compute_raw_factors_and_missing_handling():
    closes = trending_closes()
    volumes = [1000.0] * 60 + [3000.0] * 5  # 5-day avg / 20-day avg > 1
    raw = compute_raw_factors(closes, volumes)
    assert raw.momentum_20_pct == pytest.approx((closes[-1] / closes[-21] - 1) * 100, abs=0.01)
    assert raw.momentum_60_pct == pytest.approx((closes[-1] / closes[-61] - 1) * 100, abs=0.01)
    assert raw.trend_ma20_pct is not None and raw.trend_ma20_pct > 0
    assert raw.trend_ma60_pct is not None and raw.trend_ma60_pct > 0
    assert raw.volume_ratio_5_20 is not None and raw.volume_ratio_5_20 > 1
    assert raw.volatility_20_ann_pct is not None

    short = compute_raw_factors([10.0, 11.0], [100.0, 100.0])
    assert short.momentum_20_pct is None
    assert short.momentum_60_pct is None
    assert short.trend_ma20_pct is None
    assert short.trend_ma60_pct is None
    assert short.volume_ratio_5_20 is None
    assert short.volatility_20_ann_pct is None


def test_percentile_scores_handles_ties_missing_and_reverse():
    scores = percentile_scores([10.0, 20.0, 20.0, None])
    assert scores[0] == pytest.approx(0.0)
    assert scores[1] == pytest.approx(75.0)
    assert scores[2] == pytest.approx(75.0)
    assert scores[3] == NEUTRAL_SCORE

    reverse = percentile_scores([1.0, 3.0], higher_is_better=False)
    assert reverse[0] == pytest.approx(100.0)
    assert reverse[1] == pytest.approx(0.0)

    assert percentile_scores([None, float("nan")]) == [NEUTRAL_SCORE, NEUTRAL_SCORE]
    assert percentile_scores([42.0]) == [NEUTRAL_SCORE]


def test_score_factor_universe_ranking_scores_and_missing_neutral():
    strong = FactorInput(
        security_id=1, closes=trending_closes(step=1.0), volumes=[1000.0] * 60 + [4000.0] * 2
    )
    weak = FactorInput(
        security_id=2, closes=trending_closes(step=-0.05, start=20.0), volumes=[1000.0] * 62
    )
    missing = FactorInput(security_id=3, closes=[10.0, 11.0], volumes=[1.0, 1.0])
    rows = score_factor_universe([weak, missing, strong])
    assert [row.security_id for row in rows] == [1, 3, 2]
    assert [row.rank for row in rows] == [1, 2, 3]
    by_id = {row.security_id: row for row in rows}
    assert set(by_id[1].factor_scores) == set(FACTOR_NAMES)
    assert by_id[1].total_score >= by_id[2].total_score
    # Missing series gets neutral 50 on every factor and no exception.
    assert all(score == NEUTRAL_SCORE for score in by_id[3].factor_scores.values())
    assert 0.0 <= by_id[1].total_score <= 100.0
    assert by_id[3].raw.momentum_20_pct is None


def test_score_factor_universe_custom_weights_change_total():
    steady = FactorInput(1, trending_closes(step=0.01), [1000.0] * 61)
    volatile_closes = [20.0 * (1.1 if i % 2 == 0 else 0.9) for i in range(61)]
    volatile = FactorInput(2, volatile_closes, [1000.0] * 61)
    only_momentum = score_factor_universe(
        [steady, volatile], {"momentum": 1, "trend": 0, "volume": 0, "low_volatility": 0}
    )
    only_low_vol = score_factor_universe(
        [steady, volatile], {"momentum": 0, "trend": 0, "volume": 0, "low_volatility": 1}
    )
    by_id = {row.security_id: row for row in only_momentum}
    assert by_id[1].total_score == pytest.approx(by_id[1].factor_scores["momentum"])
    by_id_lv = {row.security_id: row for row in only_low_vol}
    assert by_id_lv[1].total_score == pytest.approx(by_id_lv[1].factor_scores["low_volatility"])
    # Calm series has lower volatility than alternating ±10% -> higher low-vol score.
    assert by_id_lv[1].factor_scores["low_volatility"] > by_id_lv[2].factor_scores["low_volatility"]


def test_score_factor_universe_empty_and_constant_universe():
    assert score_factor_universe([]) == []
    rows = score_factor_universe(
        [
            FactorInput(1, [10.0] * 61, [500.0] * 61),
            FactorInput(2, [20.0] * 61, [500.0] * 61),
        ],
        DEFAULT_FACTOR_WEIGHTS,
    )
    assert len(rows) == 2
    assert all(0.0 <= row.total_score <= 100.0 for row in rows)
    assert all(0.0 <= score <= 100.0 for row in rows for score in row.factor_scores.values())


def test_factor_screener_router_paths_registered():
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/market/screener/score" in paths
    assert "/api/v1/market/screener/presets" in paths
    assert "/api/v1/market/screener/presets/{preset_id}" in paths
