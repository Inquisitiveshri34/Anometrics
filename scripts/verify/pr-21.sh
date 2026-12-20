#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-21 verification =="

step "lint" make lint
step "all tests" make test
step "PR-21 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr21_google_ads.py -q"
! grep -rn "developer_token" backend/anometrics/sources/google_ads.py && pass "no developer token in the adapter" || fail "remove developer_token usage"
! grep -rnE "\.(mutate|Mutate)[A-Za-z_]*\(" backend/anometrics && pass "no mutate calls anywhere" || fail "mutate call found"
grep -q "google-ads" backend/pyproject.toml && pass "google-ads dependency pinned" || fail "google-ads dependency missing"

if [ -f .env ] && grep -q "^GOOGLE_ADS_REFRESH_TOKEN=." .env && [ -n "${GOOGLE_ADS_TEST_CUSTOMER_ID:-}" ]; then
  info "real smoke test against the Google Ads test account $GOOGLE_ADS_TEST_CUSTOMER_ID"
  step "accounts add (real API)" bash -c "cd backend && uv run anometrics accounts add --google-ads $GOOGLE_ADS_TEST_CUSTOMER_ID || true"
  step "ingest (real API)" bash -c "cd backend && uv run anometrics ingest --source google_ads --account $GOOGLE_ADS_TEST_CUSTOMER_ID"
else
  info "skipping the real smoke test (set GOOGLE_ADS_* in .env and export GOOGLE_ADS_TEST_CUSTOMER_ID to run it)"
fi

echo "All PR-21 checks passed."
