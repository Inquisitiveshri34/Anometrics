#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-23 verification (local part) =="
need docker
need curl

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "lint" make lint
step "all tests" make test
step "PR-23 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr23_ready.py -q"

# Same linter and version as CI (hadolint-action v3.1.0 runs hadolint 2.12.0, default threshold).
for dockerfile in backend/Dockerfile frontend/Dockerfile; do
  step "hadolint $dockerfile" bash -c "docker run --rm -i hadolint/hadolint:v2.12.0 < $dockerfile"
done

step "build production API image" docker build --target runtime -t anometrics-api:verify backend
step "build production web image" docker build --target runtime -t anometrics-web:verify -f frontend/Dockerfile .
uid="$(docker run --rm --entrypoint id anometrics-api:verify -u)"
[ "$uid" != "0" ] && pass "API image runs as non-root ($uid)" || fail "API image runs as root"

net="$(docker compose ps -q db | xargs docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
docker rm -f anometrics-api-verify >/dev/null 2>&1 || true
docker run -d --name anometrics-api-verify --network "$net" -p 18080:8080 \
  -e ANOMETRICS_ENV=cloud -e JWT_SIGNING_KEY="$(head -c 48 /dev/urandom | base64)" \
  -e DATABASE_URL=postgresql+psycopg://anometrics:anometrics@db:5432/anometrics \
  -e APP_BASE_URL=http://localhost:18081 anometrics-api:verify >/dev/null
trap 'docker rm -f anometrics-api-verify anometrics-web-verify >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 60); do curl -fsS http://localhost:18080/api/v1/ready >/dev/null 2>&1 && break; sleep 1; done
expect_eq "production API /ready" "$(curl -fsS http://localhost:18080/api/v1/ready)" '{"status":"ready"}'

docker run -d --name anometrics-web-verify --network "$net" -p 18081:8080 \
  -e API_UPSTREAM=http://anometrics-api-verify:8080 anometrics-web:verify >/dev/null
for _ in $(seq 1 30); do curl -fsS http://localhost:18081/ >/dev/null 2>&1 && break; sleep 1; done
headers="$(curl -fsS -D - -o /dev/null http://localhost:18081/ | tr -d '\r' | tr 'A-Z' 'a-z')"
for h in "content-security-policy:" "strict-transport-security:" "x-content-type-options: nosniff" "referrer-policy:"; do
  expect_contains "web header $h" "$headers" "$h"
done
expect_contains "SPA fallback serves index.html" "$(curl -fsS http://localhost:18081/alerts/some-id)" "<app-root"

! grep -q "credentials_json" .github/workflows/deploy.yml && pass "deploy uses Workload Identity (no JSON key)" || fail "credentials_json found"
grep -q "workload_identity_provider" .github/workflows/deploy.yml && pass "WIF configured" || fail "WIF missing"
grep -q "needs.check-config.outputs.configured == 'true'" .github/workflows/deploy.yml && grep -q "::notice" .github/workflows/deploy.yml \
  && pass "deploy skips with a notice until the GCP variables are set" || fail "deploy.yml has no config guard"
bash -n deploy/scripts/bootstrap-gcp.sh && bash -n deploy/scripts/scheduler.sh && pass "deploy scripts parse" || fail "deploy script syntax"
grep -qiE "OD1.*(closed|decided|accepted)" docs/planning/decision-log.md && grep -qiE "OD4.*(closed|decided|accepted)" docs/planning/decision-log.md \
  && pass "OD1 and OD4 recorded" || fail "close OD1 and OD4"

echo "Local PR-23 checks passed. Now do the cloud checks in section 7."
