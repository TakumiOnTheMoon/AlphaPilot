"""Phase U Stage 5: safe CSV rendering (formula injection protection)."""

from __future__ import annotations

import csv
import io
from collections.abc import Mapping, Sequence
from typing import Any

FORMULA_PREFIXES = ("=", "+", "-", "@")
DANGEROUS_LEADING_CHARS = FORMULA_PREFIXES + ("\t", "\r")


def csv_safe(value: Any) -> str:
    """Escape spreadsheet formula prefixes on string cells; keep numeric cells numeric."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text and text[0] in DANGEROUS_LEADING_CHARS:
        return "'" + text
    return text


def render_csv(headers: Sequence[Any], rows: Sequence[Sequence[Any] | Mapping[str, Any]]) -> str:
    """Render RFC-4180-ish CSV with LF line endings and formula-injection escaping."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([csv_safe(h) for h in headers])
    header_list = [str(h) for h in headers]
    for row in rows:
        if isinstance(row, Mapping):
            values = [row.get(key) for key in header_list]
        else:
            values = list(row)
        writer.writerow([csv_safe(v) for v in values])
    return output.getvalue()
