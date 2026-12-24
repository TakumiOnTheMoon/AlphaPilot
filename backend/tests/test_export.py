"""Phase U Stage 5: DB-free CSV formula injection protection tests."""

from __future__ import annotations

import csv
import io

from app.domain.export import csv_safe, render_csv


def test_csv_safe_escapes_formula_prefixes_on_strings_only():
    assert csv_safe("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert csv_safe("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert csv_safe("-2+3") == "'-2+3"
    assert csv_safe("@SUM(1,2)") == "'@SUM(1,2)"
    assert csv_safe("\t=1+1") == "'\t=1+1"
    assert csv_safe("\r=1+1") == "'\r=1+1"
    assert csv_safe("normal") == "normal"
    assert csv_safe(None) == ""
    assert csv_safe(-12.5) == "-12.5"
    assert csv_safe(100) == "100"
    assert csv_safe(True) == "true"
    assert csv_safe(False) == "false"


def test_render_csv_handles_quotes_newlines_and_injection():
    headers = ["id", "note", "amount"]
    rows = [
        [1, '=HYPERLINK("http://evil")', -50.25],
        [2, 'normal, with "quote"\nand newline', 12],
        [3, "@cmd", None],
    ]
    text = render_csv(headers, rows)
    assert text.endswith("\n")
    parsed = list(csv.reader(io.StringIO(text)))
    assert parsed[0] == headers
    assert parsed[1][1].startswith("'=HYPERLINK")
    assert parsed[1][2] == "-50.25"
    assert parsed[2][1] == 'normal, with "quote"\nand newline'
    assert parsed[3][1] == "'@cmd"
    assert parsed[3][2] == ""


def test_render_csv_accepts_mapping_rows():
    text = render_csv(["code", "name"], [{"code": "600000", "name": "=bad"}])
    parsed = list(csv.reader(io.StringIO(text)))
    assert parsed[1] == ["600000", "'=bad"]
