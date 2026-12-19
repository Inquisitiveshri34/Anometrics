#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-18 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-18 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr18_workflow.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite (seed rebuilds demo data)" make e2e
step "E2E: whole suite again (repeatable)" bash -c "cd frontend && npm run e2e"

echo "All PR-18 checks passed."
