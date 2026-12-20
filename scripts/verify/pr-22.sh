#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-22 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "PR-22 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr22_ops.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "E2E: whole suite" make e2e

before="$(psql_q "SELECT count(*) FROM anomalies")"
out="$(anometrics backfill --account ACC1 --from 2026-01-20 --to 2026-01-31 --dry-run)"
expect_contains "dry run banner printed" "$out" "DRY RUN"
expect_eq "dry run changed nothing" "$(psql_q "SELECT count(*) FROM anomalies")" "$before"

echo "All PR-22 checks passed."
