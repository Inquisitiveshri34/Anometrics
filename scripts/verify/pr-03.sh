#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-03 verification =="
need docker
need npm
need curl

step "install dependencies"  make bootstrap
step "lint (backend + frontend)" make lint
step "unit tests (backend + frontend)" make test-unit
step "production build of the frontend" bash -c "cd frontend && npm run build"
step "docker compose build" docker compose build
step "docker compose up" make up

info "waiting for services"
for _ in $(seq 1 120); do
  curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break
  sleep 1
done

state="$(docker compose ps --format '{{.Service}} {{.State}}' | sort | tr '\n' ' ')"
for svc in api db mailpit web; do expect_contains "service running: $svc" "$state" "$svc running"; done
docker compose ps db | grep -q "healthy" && pass "db healthy" || fail "db not healthy"

expect_eq "API health direct" "$(curl -fsS "$API_BASE/health")" '{"status":"ok"}'
expect_eq "API health through the Angular proxy" "$(curl -fsS "$WEB_BASE/api/v1/health")" '{"status":"ok"}'
expect_contains "Angular page served" "$(curl -fsS "$WEB_BASE")" "<app-root"
curl -fsS http://localhost:8025 >/dev/null && pass "Mailpit UI reachable" || fail "Mailpit not reachable"
docker compose exec -T api anometrics version | grep -qi anometrics && pass "CLI available in api container" || fail "CLI not on PATH in container"

echo "All PR-03 checks passed. (Stack left running; 'make down' to stop.)"
