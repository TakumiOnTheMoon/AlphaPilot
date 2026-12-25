"""A03: consolidated safe CSV export helpers (UTF-8 BOM + formula-injection protection).

Pure functions shared by backtest / research CSV endpoints so every export follows the same
escaping, newline and attachment-header conventions. Zero behaviour change vs. legacy helpers.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi.responses import Response

from app.domain.export import render_csv

CSV_BOM = "\ufeff"


def safe_csv_bytes(
    headers: Sequence[Any], rows: Sequence[Sequence[Any] | Mapping[str, Any]]
) -> bytes:
    """Render headers + rows to UTF-8 BOM bytes with formula-injection escaping."""
    return (CSV_BOM + render_csv(headers, rows)).encode("utf-8")


def safe_csv_response(
    filename: str,
    headers: Sequence[Any],
    rows: Sequence[Sequence[Any] | Mapping[str, Any]],
) -> Response:
    """Build a standard attachment CSV Response (BOM, nosniff, no-store)."""
    return Response(
        content=safe_csv_bytes(headers, rows),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
