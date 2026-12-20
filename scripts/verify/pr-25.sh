#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-25 verification =="

step "lint" make lint
step "all tests" make test
step "PR-25 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr25_evaluation.py -q"
for m in synthetic_seasonal_v1 synthetic_small_v1 synthetic_shift_v1; do
  step "generate + validate $m" bash -c "cd backend && uv run anometrics data generate ../data/manifests/$m.yaml && uv run anometrics data validate ../data/manifests/$m.yaml"
done
[ -s docs/evaluation/evaluation-report.md ] && pass "evaluation report written" || fail "write docs/evaluation/evaluation-report.md"
grep -q "synthetic_v1" docs/evaluation/evaluation-report.md && pass "report covers synthetic_v1" || fail "report must cover synthetic_v1"
grep -qiE "limitation" docs/evaluation/evaluation-report.md && pass "report states limitations" || fail "add a limitations section"
info "full grid: run 'make eval' (slow) before writing the final numbers into the report"

echo "All PR-25 checks passed."
