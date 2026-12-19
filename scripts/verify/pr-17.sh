#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-17 verification =="
need jq

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests (earlier locked tests must still pass)" make test
step "PR-17 locked backend tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr17_auth.py -q"
step "API client regenerated" make api-client
git diff --quiet -- openapi/ frontend/src/app/core/api/ && pass "contract committed" || fail "commit regenerated contract"
step "seed E2E users" make seed-e2e
step "E2E: whole suite (now logged in)" bash -c "cd frontend && E2E_SKIP_SEED=1 npm run e2e"

code="$(curl -s -o /dev/null -w '%{http_code}' "$API_BASE/accounts")"
expect_eq "anonymous /accounts is 401" "$code" "401"
token="$(curl -fsS -X POST "$API_BASE/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"meera@example.com","password":"demo-password-123"}' | jq -r .access_token)"
[ -n "$token" ] && [ "$token" != "null" ] && pass "demo login works" || fail "demo login failed"
names="$(curl -fsS "$API_BASE/accounts" -H "Authorization: Bearer $token" | jq -r '[.items[].name] | join(",")')"
expect_eq "meera sees only her account" "$names" "Décor Store"

echo "All PR-17 checks passed."
