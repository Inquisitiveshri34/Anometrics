#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-11 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-11 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr11_dashboard_api.py -q"

if [ "$(psql_q "SELECT count(*) FROM alerts")" = "0" ]; then step "seed demo data" make seed-demo; fi

acc="$(api GET /accounts | jq -r '.items[] | select(.name=="Décor Store") | .id')"
[ -n "$acc" ] && pass "GET /accounts lists Décor Store" || fail "Décor Store missing"
kpis="$(api GET "/accounts/$acc/kpis?from=2026-02-08&to=2026-02-14")"
expect_eq "4+ KPI cards" "$(echo "$kpis" | jq '[.kpis[] | select(.key=="cost" or .key=="clicks" or .key=="conversions" or .key=="cpa")] | length')" "4"
expect_contains "money formatted in rupees" "$(echo "$kpis" | jq -r '.kpis[0].value_display')" "₹"
camp="$(api GET "/accounts/$acc/campaigns?from=2026-02-08&to=2026-02-14" | jq -r '.items[] | select(.name=="Campaign X") | .id')"
spike="$(api GET "/campaigns/$camp/series?metric=cost&from=2026-01-01&to=2026-02-14" | jq -r '.points[] | select(.date=="2026-01-25") | .anomaly.severity')"
expect_eq "spike marker on 2026-01-25" "$spike" "critical"
code="$(curl -s -o /tmp/p.json -w '%{http_code}' "$API_BASE/accounts/00000000-0000-0000-0000-000000000000")"
expect_eq "404 for unknown account" "$code" "404"
expect_eq "problem details code" "$(jq -r .code /tmp/p.json)" "NOT_FOUND"

echo "All PR-11 checks passed."
