#!/usr/bin/env bash
# Idempotent local environment initializer for AlphaPilot.
# Copies each *.example template to its local (gitignored) config ONLY if missing.
# Never overwrites existing files. Sets chmod 600 on generated secret files.
# Usage: bash scripts/init_env.sh [--with-prod]
#   --with-prod  also generate .env.production with a random POSTGRES_PASSWORD
#                (never printed / never echoed).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_PROD=0
for arg in "$@"; do
  case "$arg" in
    --with-prod) WITH_PROD=1 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

gen_hex() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    python3 -c 'import secrets; print(secrets.token_hex(24))'
  fi
}

# copy_if_missing <example> <target> <chmod-mode>
copy_if_missing() {
  local example="$1" target="$2" mode="$3"
  if [ ! -f "$example" ]; then
    echo "SKIP (missing template): $example"
    return 0
  fi
  if [ -f "$target" ]; then
    echo "KEEP (exists): $target"
    return 0
  fi
  cp "$example" "$target"
  chmod "$mode" "$target"
  echo "CREATE: $target (mode $mode)"
}

# Local development configs (root + backend + frontend)
copy_if_missing "$ROOT/.env.example" "$ROOT/.env.local" 600
copy_if_missing "$ROOT/backend/.env.example" "$ROOT/backend/.env" 600
copy_if_missing "$ROOT/frontend/.env.example" "$ROOT/frontend/.env.local" 600
copy_if_missing "$ROOT/.env.deploy.example" "$ROOT/.env.deploy" 600

if [ "$WITH_PROD" -eq 1 ]; then
  PROD="$ROOT/.env.production"
  if [ -f "$PROD" ]; then
    echo "KEEP (exists): $PROD"
  else
    cp "$ROOT/.env.production.example" "$PROD"
    chmod 600 "$PROD"
    PW="$(gen_hex)"
    # Replace placeholder password without echoing it; portable across GNU/BSD sed.
    python3 - "$PROD" "$PW" <<'PY'
import sys
path, pw = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as f:
    text = f.read()
text = text.replace("CHANGE_ME_STRONG_RANDOM_PASSWORD", pw)
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
    echo "CREATE: $PROD (mode 600, random POSTGRES_PASSWORD generated; not shown)"
  fi
fi

echo "init_env.sh complete. Real env files are gitignored; never commit them."
