#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-15 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: shell + overview + campaign" bash -c "cd frontend && npx playwright test -c e2e/playwright.config.ts tests/shell.spec.ts tests/overview.spec.ts tests/campaign.spec.ts"
step "frontend build within budget" bash -c "cd frontend && npm run build"
grep -q "OD3" docs/planning/decision-log.md && grep -qiE "OD3.*(closed|decided|accepted)" docs/planning/decision-log.md \
  && pass "OD3 recorded as decided" || fail "close OD3 in docs/planning/decision-log.md"
imports="$(grep -rlE "from '(echarts|chart\.js|d3)" frontend/src/app | grep -v chart-adapter.ts || true)"
[ -z "$imports" ] && pass "chart library imported only in chart-adapter.ts" || fail "chart library imported elsewhere: $imports"

echo "All PR-15 checks passed."
