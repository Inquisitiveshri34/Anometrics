#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-07 verification =="

step "lint" make lint
step "all tests" make test
step "PR-07 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr07_generator.py -q"

step "generate synthetic_mini" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_mini.yaml"
h1="$(sha256sum data/raw/synthetic_mini.csv | cut -d' ' -f1)"
step "generate synthetic_mini again" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_mini.yaml"
h2="$(sha256sum data/raw/synthetic_mini.csv | cut -d' ' -f1)"
expect_eq "deterministic output" "$h1" "$h2"
grep -q "$h1" data/manifests/synthetic_mini.yaml && pass "checksum written into manifest" || fail "checksum not written"
step "validate synthetic_mini" bash -c "cd backend && uv run anometrics data validate ../data/manifests/synthetic_mini.yaml"

step "generate synthetic_v1" bash -c "cd backend && uv run anometrics data generate ../data/manifests/synthetic_v1.yaml"
step "validate synthetic_v1" bash -c "cd backend && uv run anometrics data validate ../data/manifests/synthetic_v1.yaml"
n="$(($(wc -l < data/labels/synthetic_v1.labels.csv) - 1))"
[ "$n" -ge 15 ] && pass "synthetic_v1 has >= 15 label rows ($n)" || fail "synthetic_v1 labels too few ($n)"
types="$(cut -d, -f5 data/labels/synthetic_v1.labels.csv | tail -n +2 | sort -u | wc -l | tr -d ' ')"
expect_eq "synthetic_v1 covers all 9 anomaly types" "$types" "9"
git diff --quiet -- data/labels/ && pass "committed labels are up to date" || fail "labels changed after generation: commit them"

echo "All PR-07 checks passed."
