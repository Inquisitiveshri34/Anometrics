#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-06 verification =="

step "stack up" make up
for _ in $(seq 1 90); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-06 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr06_ingest.py -q"

info "loading a small dataset into the compose database"
docker compose exec -T api python - <<'PY'
from datetime import date
from pathlib import Path
from tests.helpers.datasets import daily_rows, write_dataset
rows = daily_rows("VERIFY", "C1", date(2026, 1, 1), 20) + daily_rows("VERIFY", "C2", date(2026, 1, 1), 20)
write_dataset(Path("/tmp/verify06"), rows, dataset_id="verify06")
PY
psql_q "DELETE FROM daily_metrics WHERE campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')" >/dev/null

step "first ingest"  anometrics ingest --source dataset --manifest /tmp/verify06/verify06.yaml --as-of 2026-01-21
expect_eq "40 rows loaded" "$(psql_q "SELECT count(*) FROM daily_metrics d JOIN campaigns c ON c.id=d.campaign_id JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY'")" "40"
step "second ingest" anometrics ingest --source dataset --manifest /tmp/verify06/verify06.yaml --as-of 2026-01-21
expect_eq "second run upserted nothing" \
  "$(psql_q "SELECT rows_upserted FROM job_runs WHERE job_type='ingest' AND account_id IS NOT NULL ORDER BY started_at DESC LIMIT 1")" "0"
expect_eq "no revisions after re-run" \
  "$(psql_q "SELECT count(*) FROM daily_metrics WHERE revision > 0 AND campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')")" "0"

info "removing the VERIFY account so later UI tests only see demo data"
psql_q "DELETE FROM daily_metrics WHERE campaign_id IN (SELECT c.id FROM campaigns c JOIN accounts a ON a.id=c.account_id WHERE a.external_id='VERIFY')" >/dev/null
psql_q "DELETE FROM campaigns WHERE account_id IN (SELECT id FROM accounts WHERE external_id='VERIFY')" >/dev/null
psql_q "DELETE FROM accounts WHERE external_id='VERIFY'" >/dev/null

echo "All PR-06 checks passed."
