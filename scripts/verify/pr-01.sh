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
