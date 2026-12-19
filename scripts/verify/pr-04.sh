#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-04 verification =="
need docker

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate compose database" make migrate
step "lint" make lint
step "all tests (unit + integration)" make test
step "PR-04 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr04_schema.py -q"

tables="$(psql_q "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname='public'")"
for t in accounts campaigns daily_metrics detection_settings job_runs login_attempts refresh_tokens settings_history user_accounts users; do
  expect_contains "table $t in compose db" "$tables" "$t"
done
expect_eq "view v_campaign_daily in compose db" \
  "$(psql_q "SELECT count(*) FROM pg_views WHERE viewname='v_campaign_daily'")" "1"
expect_eq "alembic at head (4 revisions applied)" \
  "$(psql_q "SELECT count(*) FROM alembic_version")" "1"

echo "All PR-04 checks passed."
