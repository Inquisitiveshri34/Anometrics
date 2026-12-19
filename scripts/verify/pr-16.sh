#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-16 verification (MVP) =="

step "stack up" make up
for _ in $(seq 1 120); do curl -fsS "$WEB_BASE" >/dev/null 2>&1 && curl -fsS "$API_BASE/health" >/dev/null 2>&1 && break; sleep 1; done
stack_up
step "migrate" make migrate
step "lint" make lint
step "all unit + integration tests" make test
step "E2E: full suite so far" make e2e
step "frontend build within budget" bash -c "cd frontend && npm run build"
grep -q "\[0.1.0\]" CHANGELOG.md && pass "CHANGELOG has the 0.1.0 section" || fail "add the 0.1.0 section to CHANGELOG.md"

echo "All PR-16 checks passed. After merging: git tag v0.1.0 && git push --tags"
