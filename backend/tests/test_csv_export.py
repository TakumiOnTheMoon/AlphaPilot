"""A03 consolidated safe CSV export helper tests."""

from __future__ import annotations

from app.domain.export import csv_safe
from app.services.csv_export import safe_csv_bytes, safe_csv_response


def test_bom_and_formula_injection_protection():
    raw = safe_csv_bytes(["strategy", "label"], [["=cmd", "+2+3"], ["-1+1", "@SUM(A1)"]])
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8").lstrip("\ufeff")
    lines = text.splitlines()
    assert lines[0] == "strategy,label"
    assert "'=cmd" in lines[1]
    assert "'+2+3" in lines[1]
    assert "'-1+1" in lines[2]
    assert "'@SUM(A1)" in lines[2]


def test_newline_comma_quoting_and_numeric_cells():
    raw = safe_csv_bytes(["a", "b"], [["hello, world", "line1\nline2"], [1.23, -0.5]])
    text = raw.decode("utf-8").lstrip("\ufeff")
    lines = text.splitlines()
    assert lines[0] == "a,b"
    assert '"hello, world"' in lines[1]
    assert '"line1\nline2"' in text
    assert lines[-1] == "1.23,-0.5"
    assert csv_safe(1.23) == "1.23"


def test_empty_rows_and_response_headers():
    raw = safe_csv_bytes(["a", "b"], [])
    assert raw.decode("utf-8") == "\ufeffa,b\n"
    resp = safe_csv_response("report.csv", ["a"], [["x"]])
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "no-store"
    assert "report.csv" in resp.headers["content-disposition"]
