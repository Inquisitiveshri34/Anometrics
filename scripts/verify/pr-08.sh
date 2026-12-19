#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-08 verification =="

step "lint (incl. import contracts)" make lint
step "all tests" make test
step "PR-08 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py -q"
step "detect coverage >= 90%" bash -c "cd backend && uv run pytest tests/acceptance/test_pr08_scoring.py tests/unit/detect \
  --cov=anometrics.detect --cov-report=term-missing --cov-fail-under=90 -q"
! grep -rE "^(from|import) (sqlalchemy|fastapi|httpx|google|anometrics\.(db|api|repositories|services|jobs))" backend/anometrics/detect \
  && pass "detect package has no forbidden imports" || fail "forbidden import in anometrics/detect"

echo "All PR-08 checks passed."
