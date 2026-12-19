#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-10 verification =="

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-10 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr10_pipeline.py -q"

info "resetting compose data and seeding synthetic_mini (takes about a minute)"
psql_q "TRUNCATE notifications, alert_events, anomalies, alerts, campaign_mutes, daily_metrics, job_runs, settings_history, detection_settings, user_accounts, campaigns, accounts CASCADE" >/dev/null
step "make seed-demo" make seed-demo

expect_eq "6 campaigns loaded" "$(psql_q "SELECT count(*) FROM campaigns")" "6"
expect_eq "45 days per campaign" "$(psql_q "SELECT count(DISTINCT metric_date) FROM daily_metrics")" "45"
crit="$(psql_q "SELECT count(*) FROM alerts WHERE severity='critical' AND status='open'")"
[ "$crit" -ge 4 ] && pass "at least 4 open critical alerts ($crit)" || fail "expected >= 4 critical alerts, got $crit"
expect_eq "budget spike alert on 2026-01-25" \
  "$(psql_q "SELECT count(*) FROM alerts a JOIN campaigns c ON c.id=a.campaign_id WHERE c.external_id='C1' AND a.metric_date='2026-01-25'")" "1"
before="$(psql_q "SELECT count(*) FROM anomalies")"
step "detect again" anometrics detect --as-of 2026-02-15
expect_eq "no duplicate anomalies after re-run" "$(psql_q "SELECT count(*) FROM anomalies")" "$before"

echo "All PR-10 checks passed."
