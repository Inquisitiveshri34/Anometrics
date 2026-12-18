#!/usr/bin/env bash
# Shared helpers for scripts/verify/pr-NN.sh. Source this file; do not run it directly.
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

if [ -t 1 ]; then GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; NC='\033[0m'
else GREEN=''; RED=''; YELLOW=''; NC=''; fi

pass() { printf "${GREEN}PASS${NC} %s\n" "$1"; }
fail() { printf "${RED}FAIL${NC} %s\n" "$1"; exit 1; }
info() { printf "${YELLOW}....${NC} %s\n" "$1"; }

# step "description" command args...  -> runs the command quietly, prints PASS or shows output and FAILs
step() {
  local name="$1"; shift
  local log; log="$(mktemp)"
  if "$@" >"$log" 2>&1; then pass "$name"; rm -f "$log"
  else cat "$log"; rm -f "$log"; fail "$name"; fi
}

need() { command -v "$1" >/dev/null 2>&1 || fail "required tool not installed: $1"; }

# expect_eq "description" "actual" "expected"
expect_eq() { [ "$2" = "$3" ] && pass "$1" || fail "$1 (expected '$3', got '$2')"; }

# expect_contains "description" "haystack" "needle"
expect_contains() { case "$2" in *"$3"*) pass "$1";; *) fail "$1 (missing '$3')";; esac; }

API_BASE="${API_BASE:-http://localhost:8000/api/v1}"
WEB_BASE="${WEB_BASE:-http://localhost:4200}"

# api GET path [curl args...]  -> prints body, fails on HTTP >= 400
api() { local method="$1" path="$2"; shift 2; curl -fsS -X "$method" "$API_BASE$path" "$@"; }

# psql_q "SQL" -> runs SQL in the compose database and prints unaligned, tuples-only output
psql_q() { docker compose exec -T db psql -U anometrics -d anometrics -At -c "$1"; }

# run the anometrics CLI inside the api container
anometrics() { docker compose exec -T api anometrics "$@"; }

stack_up() {
  curl -fsS "$API_BASE/health" >/dev/null 2>&1 || fail "stack not running: run 'make up && make migrate' first"
}
