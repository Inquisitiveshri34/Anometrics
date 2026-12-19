#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-12 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-12 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr12_alerts_api.py -q"
step "export OpenAPI" make api-client
git diff --quiet -- openapi/ && pass "committed OpenAPI is up to date" || fail "openapi/openapi.json changed: commit it"

if [ "$(psql_q "SELECT count(*) FROM alerts")" = "0" ]; then step "seed demo data" make seed-demo; fi
list="$(api GET "/alerts?severity=critical&status=open&sort=severity")"
n="$(echo "$list" | jq '.items | length')"
[ "$n" -ge 1 ] && pass "critical open alerts listed ($n)" || fail "no critical alerts listed"
expect_eq "only critical returned" "$(echo "$list" | jq '[.items[] | select(.severity != "critical")] | length')" "0"
id="$(echo "$list" | jq -r '.items[0].id')"
detail="$(api GET "/alerts/$id")"
[ "$(echo "$detail" | jq '.anomalies | length')" -ge 1 ] && pass "detail has anomalies" || fail "detail has no anomalies"
expect_eq "detail anomaly has z_score" "$(echo "$detail" | jq '.anomalies[0] | has("z_score")')" "true"

echo "All PR-12 checks passed."
