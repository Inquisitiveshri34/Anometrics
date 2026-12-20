#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-26 verification =="
bash "$(dirname "$0")/all.sh"
for f in docs/deployment/local-setup.md docs/operations/troubleshooting.md docs/user-guide/user-guide.md \
         docs/testing/release-test-report.md docs/requirements/traceability-matrix.md docs/portfolio/resume-entries.md; do
  [ -s "$f" ] && pass "doc present: $f" || fail "doc missing: $f"
done
grep -q "\[1.0.0\]" CHANGELOG.md && pass "CHANGELOG has 1.0.0" || fail "add the 1.0.0 section"
echo "All PR-26 checks passed. After merging: git tag v1.0.0 && git push --tags"
