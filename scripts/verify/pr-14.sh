#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-14 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: shell + overview" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts tests/overview.spec.ts"
step "frontend build within budget" bash -c "cd frontend && npm run build"

echo "All PR-14 checks passed."
