#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-19 verification =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-19 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr19_settings.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite" make e2e
step "E2E: whole suite again (settings reset by the fixture)" bash -c "cd frontend && npm run e2e"
expect_eq "demo account settings back to defaults after re-seed" \
  "$(make -s seed-e2e >/dev/null 2>&1; psql_q "SELECT method || ':' || window_days FROM detection_settings ds JOIN accounts a ON a.id=ds.account_id WHERE a.external_id='ACC1'")" "zscore:14"

echo "All PR-19 checks passed."
