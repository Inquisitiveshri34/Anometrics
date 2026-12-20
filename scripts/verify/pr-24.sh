#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-24 verification (local part) =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all tests" make test
step "PR-24 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr24_ops.py -q"
bash -n deploy/scripts/monitoring.sh && bash -n deploy/scripts/budget.sh && pass "ops scripts parse" || fail "ops script syntax"
step "retention runs on the compose database" anometrics retention run
# Added after the brief (approved): pinned shellcheck over every deploy script.
step "shellcheck deploy/scripts" docker run --rm -v "$PWD:/mnt" -w /mnt koalaman/shellcheck:v0.10.0 deploy/scripts/*.sh
step "demo_live ships inside the package" bash -c "cd backend && uv run pytest tests/unit/test_rolling_manifest.py -q -k packaged"
for f in docs/operations/runbook.md docs/operations/monitoring-and-logging.md; do
  [ -s "$f" ] && pass "doc present: $f" || fail "doc missing: $f"
done

echo "Local PR-24 checks passed. Now do the cloud checks in section 7."
