#!/usr/bin/env bash
# Read-only smoke test for the deployed AlphaPilot stack (run on the server).
# Checks backend /health, /ready, /api/v1/market/overview and the frontend page.
# Usage: bash scripts/smoke_test.sh [backend_port] [frontend_port]
set -euo pipefail

BACKEND_PORT="${1:-${BACKEND_PORT:-8000}}"
FRONTEND_PORT="${2:-${FRONTEND_PORT:-3000}}"
BACKEND="http://127.0.0.1:${BACKEND_PORT}"
FRONTEND="http://127.0.0.1:${FRONTEND_PORT}"

fail() { echo "FAIL: $1"; exit 1; }

check_http() {
  local url="$1" name="$2"
  local code
  code="$(curl -s -o /tmp/smoke_body.$$ -w '%{http_code}' --max-time 10 "$url" || true)"
  if [ "$code" != "200" ]; then
    echo "FAIL: ${name} -> HTTP ${code} (${url})"
    exit 1
  fi
  echo "OK: ${name} -> HTTP 200"
}

echo "== AlphaPilot smoke test =="
check_http "${BACKEND}/health" "backend /health"
check_http "${BACKEND}/api/v1/health" "backend /api/v1/health"

# When AUTH_REQUIRED=true, detailed /ready and /api/v1/market/overview are protected
# (401 by design). Verify auth state and database reachability without credentials.
CODE="$(curl -s -o /tmp/smoke_body.$$ -w '%{http_code}' --max-time 10 "${BACKEND}/api/v1/auth/me" || true)"
if [ "$CODE" != "200" ]; then
  echo "FAIL: backend /api/v1/auth/me -> HTTP ${CODE}"
  exit 1
fi
echo "OK: backend /api/v1/auth/me -> HTTP 200"
if grep -q '"auth_required":true' /tmp/smoke_body.$$; then
  echo "OK: auth required (protected probes intentionally skipped for anonymous smoke test)"
  docker compose -p "${COMPOSE_PROJECT:-alphapilot}" --env-file .env.production \
    -f docker-compose.prod.yml exec -T backend python -c \
    "from app.db.session import get_engine; conn = get_engine().connect(); conn.exec_driver_sql('SELECT 1'); conn.close(); print('db reachable')" \
    || fail "database unreachable from backend container"
else
  check_http "${BACKEND}/ready" "backend /ready"
  grep -q '"database_reachable":true' /tmp/smoke_body.$$ \
    || fail "/ready did not report database_reachable=true"
  check_http "${BACKEND}/api/v1/market/overview" "backend /api/v1/market/overview"
  grep -q '"mock_data":true' /tmp/smoke_body.$$ \
    || fail "/market/overview did not report mock_data=true"
fi

check_http "${FRONTEND}/" "frontend /"

rm -f /tmp/smoke_body.$$
echo "== ALL SMOKE CHECKS PASSED =="
