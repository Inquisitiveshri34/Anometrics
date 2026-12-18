#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-02 verification =="
need uv
need curl

step "install backend dependencies"   make bootstrap
step "lint: ruff, format, mypy, import-linter" make lint
step "unit tests"                      make test-unit
step "PR-02 locked tests"              bash -c "cd backend && uv run pytest tests/acceptance/test_pr02_skeleton.py -q"

grep -q "importlinter" backend/pyproject.toml && pass "import-linter contracts configured" || fail "import-linter contracts missing"
grep -q "backend-static" .github/workflows/ci.yml && grep -q "backend-unit" .github/workflows/ci.yml \
  && pass "CI jobs defined" || fail "CI jobs missing"

info "starting the API on port 8765"
(cd backend && exec uv run uvicorn anometrics.main:create_app --factory --port 8765 >/tmp/anometrics-api.log 2>&1) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 40); do curl -fsS http://localhost:8765/api/v1/health >/dev/null 2>&1 && break; sleep 0.25; done

body="$(curl -fsS http://localhost:8765/api/v1/health)"
expect_eq "live GET /api/v1/health" "$body" '{"status":"ok"}'
hdr="$(curl -fsS -D - -o /dev/null http://localhost:8765/api/v1/health | tr -d '\r' | grep -i '^x-request-id:' || true)"
[ -n "$hdr" ] && pass "live X-Request-ID header" || fail "X-Request-ID header missing"
curl -fsS http://localhost:8765/api/v1/docs >/dev/null && pass "OpenAPI docs page served" || fail "docs page"
grep -q '"event": *"request_finished"' /tmp/anometrics-api.log && pass "JSON request log written" || fail "no JSON request log"

echo "All PR-02 checks passed."
