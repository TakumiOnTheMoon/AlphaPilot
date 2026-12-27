"""A23: deterministic offline OpenAPI export (no DB, no lifespan)."""

from __future__ import annotations

import json
from pathlib import Path


def test_openapi_export_is_deterministic_and_offline(tmp_path: Path):
    import sys

    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    from scripts.export_openapi import export_openapi

    first = export_openapi(tmp_path / "a.json")
    second = export_openapi(tmp_path / "b.json")
    assert first.read_bytes() == second.read_bytes()
    spec = json.loads(first.read_text(encoding="utf-8"))
    assert spec["openapi"].startswith("3.")
    assert len(spec["paths"]) >= 100
    assert "/api/v1/settings/overview" in spec["paths"]
