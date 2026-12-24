"""DB-free unit tests for Phase S watchlist tag/note normalization."""

from __future__ import annotations

import pytest

from app.domain.watchlist_tags import (
    append_tags,
    normalize_note,
    normalize_tag,
    normalize_tags,
    remove_tag,
)


def test_normalize_tags_trims_dedupes_and_limits():
    assert normalize_tags([" 龙头 ", "#龙头", "低估值", "", "   "]) == ["龙头", "低估值"]
    assert normalize_tags(None) == []
    assert normalize_tags(["A", "a", "B"]) == ["A", "B"]
    assert normalize_tag(" #强势 ") == "强势"
    with pytest.raises(ValueError):
        normalize_tag("")
    with pytest.raises(ValueError):
        normalize_tag("x" * 21)
    with pytest.raises(ValueError):
        normalize_tags([f"t{i}" for i in range(9)])
    with pytest.raises(ValueError):
        normalize_tags([123])  # type: ignore[list-item]


def test_append_and_remove_tags():
    assert append_tags(["龙头"], ["低估值", "龙头"]) == ["龙头", "低估值"]
    assert remove_tag(["龙头", "低估值", "观察"], "低估值") == ["龙头", "观察"]
    assert remove_tag(["龙头"], "不存在") == ["龙头"]
    assert append_tags(None, ["新标签"]) == ["新标签"]


def test_normalize_note_limits_and_blank():
    assert normalize_note("  关注突破  ") == "关注突破"
    assert normalize_note("   ") is None
    assert normalize_note(None) is None
    with pytest.raises(ValueError):
        normalize_note("n" * 1001)
