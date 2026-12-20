#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-20 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint (templates stay pure)" make lint
step "all unit + integration tests" make test
step "PR-20 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr20_templates.py tests/acceptance/test_pr20_email.py -q"
step "E2E: whole suite (seed sends fresh emails to Mailpit)" make e2e

subjects="$(curl -fsS http://localhost:8025/api/v1/messages | jq -r '.messages[].Subject')"
expect_contains "critical spend email in Mailpit" "$subjects" "[Critical] Campaign X: spend"
expect_contains "zero-conversion email in Mailpit" "$subjects" "no conversions recorded"
grep -qiE "OD2.*(closed|decided|accepted)" docs/planning/decision-log.md && pass "OD2 recorded" || fail "close OD2 in the decision log"

echo "All PR-20 checks passed."
