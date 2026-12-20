#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== Anometrics release check =="
need docker
need npm
need uv

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "unit + integration + acceptance tests with coverage gates" make test

acceptance="$(ls backend/tests/acceptance/test_pr*.py | wc -l | tr -d ' ')"
[ "$acceptance" -ge 21 ] && pass "all backend acceptance files present ($acceptance)" || fail "expected >= 21 acceptance files, found $acceptance"
specs="$(ls frontend/e2e/tests/*.spec.ts | wc -l | tr -d ' ')"
[ "$specs" -ge 11 ] && pass "all E2E specs present ($specs)" || fail "expected >= 11 E2E specs, found $specs"

step "API contract up to date" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "install browsers" bash -c "cd frontend && npx playwright install chromium firefox webkit"
step "E2E on Chromium, Firefox and WebKit" make e2e
step "production images build" bash -c "docker build --target runtime -t anometrics-api:release backend && docker build --target runtime -t anometrics-web:release -f frontend/Dockerfile ."
step "Python dependency audit" bash -c "cd backend && uv run pip-audit"
step "npm audit (high and above)" bash -c "cd frontend && npm audit --audit-level=high"
! git ls-files | grep -E '(^|/)\.env$' && pass ".env is not committed" || fail ".env is committed"
! git ls-files data/raw | grep -v ".gitkeep" && pass "no raw data committed" || fail "raw data committed"

echo "Release check passed."
