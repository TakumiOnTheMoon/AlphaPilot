"""Phase S: pure-function watchlist tag/note normalization (DB-free)."""

from __future__ import annotations

from collections.abc import Iterable

MAX_TAGS = 8
MAX_TAG_LENGTH = 20
MAX_NOTE_LENGTH = 1000


def normalize_tag(raw: str) -> str:
    tag = str(raw).strip().lstrip("#").strip()
    if not tag:
        raise ValueError("标签不能为空")
    if len(tag) > MAX_TAG_LENGTH:
        raise ValueError(f"标签长度不能超过 {MAX_TAG_LENGTH} 个字符")
    return tag


def normalize_tags(raw: Iterable[str] | None) -> list[str]:
    """Trim, drop leading '#', dedupe case-insensitively and limit count."""
    if raw is None:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError("标签必须是字符串")
        text = item.strip().lstrip("#").strip()
        if not text:
            continue
        if len(text) > MAX_TAG_LENGTH:
            raise ValueError(f"标签长度不能超过 {MAX_TAG_LENGTH} 个字符")
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    if len(out) > MAX_TAGS:
        raise ValueError(f"标签数量不能超过 {MAX_TAGS} 个")
    return out


def append_tags(existing: Iterable[str] | None, additions: Iterable[str]) -> list[str]:
    merged = list(existing or []) + list(additions)
    return normalize_tags(merged)


def remove_tag(existing: Iterable[str] | None, tag: str) -> list[str]:
    target = normalize_tag(tag).casefold()
    return [t for t in normalize_tags(existing) if t.casefold() != target]


def normalize_note(note: str | None) -> str | None:
    if note is None:
        return None
    text = str(note).strip()
    if not text:
        return None
    if len(text) > MAX_NOTE_LENGTH:
        raise ValueError(f"备注长度不能超过 {MAX_NOTE_LENGTH} 个字符")
    return text
