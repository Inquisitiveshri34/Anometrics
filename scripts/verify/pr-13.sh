#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-13 verification =="
need npm

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "API client regenerated without changes" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "generated client is committed and current" || fail "commit the regenerated client"
step "install Playwright browser" bash -c "cd frontend && npx playwright install chromium"
step "E2E: shell (seeds data first)" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts"
step "frontend production build within budget" bash -c "cd frontend && npm run build"

echo "All PR-13 checks passed."
