# PR-01 — Repository scaffold and project hygiene

| Field | Value |
| --- | --- |
| Milestone | M0 Foundation |
| Branch | `chore/repo-scaffold` |
| Backlog | AN-001, AN-002 |
| Requirements | NFR-03 (secret hygiene), NFR-11 (conventions) |
| Depends on | — |
| Size | S |

## 1. Goal

Create a clean, well-organised repository: licence, README, changelog, contribution rules, templates, ignore rules, the `CLAUDE.md` guide, and the shared verification helper used by every later PR.

## 2. Context

The repository contains only `docs/` (the documentation set, including `docs/briefs/`) and `CLAUDE.md`. No code exists yet.

## 3. Files

**Add**

| File | Content |
| --- | --- |
| `README.md` | Title "Anometrics", one-line pitch ("Catch budget leaks and broken tracking the next morning, not next week."), sections: Problem, What it does (5 bullets from `docs/01-project-overview.md`), Status ("In development"), Planned stack, Documentation (link to `docs/`), Author ("Diya Shrivastava"), Licence |
| `LICENSE` | MIT, `Copyright (c) 2026 Diya Shrivastava` |
| `CHANGELOG.md` | Keep a Changelog header + `## [Unreleased]` with `### Added` → "Repository scaffold" |
| `CONTRIBUTING.md` | Branch names `type/short-name`; Conventional Commits; PR checklist (same as the template); "run `make lint && make test` and the PR's verify script before opening a PR"; locked-test rule from `CLAUDE.md` |
| `.gitignore` | Python (`__pycache__/`, `*.pyc`, `.venv/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `.coverage`, `coverage.xml`, `htmlcov/`), Node (`node_modules/`, `dist/`, `.angular/`), env (`.env`, `.env.*`, `!.env.example`), data (`data/raw/*`, `!data/raw/.gitkeep`), Playwright (`frontend/test-results/`, `frontend/playwright-report/`, `frontend/blob-report/`), OS/editor files (`.DS_Store`, `.idea/`, `.vscode/` except `.vscode/extensions.json`) |
| `.editorconfig` | `root = true`; UTF-8; LF; final newline; trim trailing whitespace; `indent_size = 4` for `*.py`; `indent_size = 2` for `*.{ts,js,mjs,json,yml,yaml,html,css,md}`; `indent_style = tab` for `Makefile` |
| `.env.example` | Comment header "Copy to .env. Never commit .env." and the variables `ANOMETRICS_ENV=local`, `LOG_LEVEL=INFO` (later PRs append) |
| `Makefile` | `.PHONY` list; targets `bootstrap lint test-unit test-int test up down migrate seed-demo seed-e2e api-client e2e` that each print `"<target>: not available yet (added in a later PR)"` and exit 0; a `help` target listing targets |
| `.github/pull_request_template.md` | Sections: Linked items (brief, AN-xxx, AC-xx.y) · What changed · How I tested (commands + verify script output) · Locked test changes (should be "None") · Screenshots · Checklist (tests, docs, CHANGELOG, no secrets, migration downgrade, verify script PASS) |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | Form: summary, steps, expected, actual, severity (S1–S4 dropdown), run ID / logs |
| `.github/ISSUE_TEMPLATE/feature_request.yml` | Form: story ID, problem, proposal, acceptance criteria |
| `.github/dependabot.yml` | Version 2; weekly updates for `pip` in `/backend`, `npm` in `/frontend`, `github-actions` in `/` |
| `backend/.gitkeep`, `frontend/.gitkeep`, `deploy/.gitkeep`, `data/raw/.gitkeep`, `data/manifests/.gitkeep`, `data/labels/.gitkeep` | Keep folders |
| `data/README.md` | Rule: raw data files are never committed; manifests and generators are. "Datasets" table to be filled in PR-07 |
| `scripts/verify/common.sh` | Shared helper (exact content in §5) |
| `scripts/verify/pr-01.sh` | Verify script (exact content in §6) |

**Modify:** none (`docs/` and `CLAUDE.md` are already present; do not change them).

## 4. Implementation notes

- Keep the README short; it grows with later PRs.
- `scripts/verify/*.sh` must be executable (`chmod +x`).

## 5. Shared helper — create exactly

`scripts/verify/common.sh`

```bash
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
```

## 6. Verify script — create exactly

`scripts/verify/pr-01.sh`

```bash
#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-01 verification =="

for f in README.md LICENSE CHANGELOG.md CONTRIBUTING.md CLAUDE.md .gitignore .editorconfig \
         .env.example Makefile .github/pull_request_template.md \
         .github/ISSUE_TEMPLATE/bug_report.yml .github/ISSUE_TEMPLATE/feature_request.yml \
         .github/dependabot.yml data/README.md scripts/verify/common.sh; do
  [ -f "$f" ] && pass "exists: $f" || fail "missing: $f"
done

for d in backend frontend deploy data/raw data/manifests data/labels docs/briefs; do
  [ -d "$d" ] && pass "folder: $d" || fail "missing folder: $d"
done

git check-ignore -q .env                      && pass ".env is ignored"              || fail ".env is NOT ignored"
git check-ignore -q .env.local                && pass ".env.local is ignored"        || fail ".env.local is NOT ignored"
! git check-ignore -q .env.example            && pass ".env.example is tracked"      || fail ".env.example is ignored"
git check-ignore -q data/raw/example.csv      && pass "data/raw files are ignored"   || fail "data/raw files are NOT ignored"
git check-ignore -q backend/.venv/x           && pass ".venv is ignored"             || fail ".venv is NOT ignored"
git check-ignore -q frontend/node_modules/x   && pass "node_modules is ignored"      || fail "node_modules is NOT ignored"

grep -q "Diya Shrivastava" LICENSE            && pass "licence names the author"     || fail "licence author missing"
grep -q "MIT" LICENSE                         && pass "MIT licence"                  || fail "not MIT"
grep -q "Unreleased" CHANGELOG.md             && pass "changelog has Unreleased"     || fail "changelog format"
grep -qi "locked" .github/pull_request_template.md && pass "PR template has locked-test section" || fail "PR template incomplete"
make help >/dev/null                          && pass "make help works"              || fail "make help"
[ -x scripts/verify/pr-01.sh ]                && pass "verify script executable"     || fail "chmod +x scripts/verify/*.sh"

echo "All PR-01 checks passed."
```

## 7. Tests

No code yet, so no unit tests. The verify script is the test.

## 8. Manual checks before merge

| # | Check | Expected |
| --- | --- | --- |
| 1 | `bash scripts/verify/pr-01.sh` | All `PASS` |
| 2 | Push the branch and open a draft PR | The PR template fills the description |
| 3 | GitHub → Settings → Code security: enable secret scanning + push protection | Both on |
| 4 | GitHub → Settings → Branches: protect `main` (require PR, linear history, no force push) | Saved (status checks added in PR-02) |
| 5 | View `README.md` and a doc with a Mermaid diagram on GitHub | Renders correctly |

## 9. PR description (paste)

> **PR-01 — Repository scaffold.** Adds licence, README, changelog, contributing guide, issue/PR templates, Dependabot, ignore rules, editor config, Makefile placeholders, `scripts/verify/common.sh` and `pr-01.sh`. Linked: AN-001, AN-002. Tested: `bash scripts/verify/pr-01.sh` → all PASS. Locked test changes: none.
