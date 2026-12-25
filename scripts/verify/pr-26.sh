#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-26 verification =="
# WebKit on macOS does not Tab to links or buttons, so there it runs inside the official Playwright (Linux)
# image, like CI. Chromium and Firefox stay native.
docker_webkit=0
if [ "$(uname -s)" = "Darwin" ]; then docker_webkit=1; export E2E_SKIP_WEBKIT=1; fi
bash "$(dirname "$0")/all.sh"
if [ "$docker_webkit" = 1 ]; then
  log="$(mktemp)"; rc=0
  bash "$ROOT/scripts/e2e-webkit-docker.sh" >"$log" 2>&1 || rc=$?
  if [ "$rc" = 0 ]; then pass "E2E on WebKit (Playwright Linux container)"; rm -f "$log"
  elif [ "$rc" = 3 ]; then
    cat "$log"; rm -f "$log"
    info "NOTICE: WebKit was NOT run locally (the Playwright container is unavailable). Rely on the CI e2e job."
  else cat "$log"; rm -f "$log"; fail "E2E on WebKit (Playwright Linux container)"; fi
fi
for f in docs/deployment/local-setup.md docs/operations/troubleshooting.md docs/user-guide/user-guide.md \
         docs/testing/release-test-report.md docs/requirements/traceability-matrix.md docs/portfolio/resume-entries.md; do
  [ -s "$f" ] && pass "doc present: $f" || fail "doc missing: $f"
done
grep -q "\[1.0.0\]" CHANGELOG.md && pass "CHANGELOG has 1.0.0" || fail "add the 1.0.0 section"
echo "All PR-26 checks passed. After merging: git tag v1.0.0 && git push --tags"
