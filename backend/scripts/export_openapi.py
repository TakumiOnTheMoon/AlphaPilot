"""Offline deterministic OpenAPI contract export (no DB connection, no lifespan).

Usage:
    python scripts/export_openapi.py [--output <path>]

Default output: <repo_root>/docs/openapi.json (single source of truth for frontend types).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402 - offline import only; never triggers lifespan


def export_openapi(output: Path) -> Path:
    spec = app.openapi()
    payload = json.dumps(spec, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(payload, encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Export deterministic OpenAPI JSON")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "docs" / "openapi.json",
        help="Output path (default: <repo_root>/docs/openapi.json)",
    )
    args = parser.parse_args()
    target = export_openapi(args.output)
    spec = json.loads(target.read_text(encoding="utf-8"))
    print(f"Exported {len(spec.get('paths', {}))} paths to {target}")


if __name__ == "__main__":
    main()
