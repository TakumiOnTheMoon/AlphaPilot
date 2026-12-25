"""A06: unified 422 limit guards for batch and compute-heavy endpoints.

Every violation returns HTTP 422 with a structured ``error.code`` + ``error.detail`` so
callers can distinguish limit overflow from generic validation errors.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from fastapi import HTTPException


def _limit_error(name: str, *, min_items: int, max_items: int, received: int) -> HTTPException:
    reason = "超过上限" if received > max_items else "低于下限"
    return HTTPException(
        status_code=422,
        detail={
            "error": {
                "code": "batch_limit_exceeded",
                "message": f"{name} 数量必须在 {min_items}~{max_items} 之间（当前 {received}，{reason}）",
                "detail": {
                    "name": name,
                    "min_items": min_items,
                    "max_items": max_items,
                    "received": received,
                },
            }
        },
    )


def enforce_batch_limit(
    values: Sequence[Any] | None,
    *,
    name: str,
    max_items: int,
    min_items: int = 1,
) -> list[Any]:
    """Validate a batch input sequence length and return it as a plain list."""
    items = list(values or [])
    if len(items) < min_items or len(items) > max_items:
        raise _limit_error(name, min_items=min_items, max_items=max_items, received=len(items))
    return items


def enforce_compute_limit(count: int, *, name: str, max_items: int) -> None:
    """Validate a derived compute workload (e.g. grid cell count) against a ceiling."""
    if count > max_items:
        raise _limit_error(name, min_items=1, max_items=max_items, received=count)
