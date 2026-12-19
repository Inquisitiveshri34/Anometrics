#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
echo "== PR-05 verification =="

step "lint" make lint
step "all tests" make test
step "PR-05 locked tests" bash -c "cd backend && uv run pytest tests/acceptance/test_pr05_manifest.py -q"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
(cd backend && uv run python - "$TMP" <<'PY'
import sys
from datetime import date
from pathlib import Path
from tests.helpers.datasets import DELETE, daily_rows, write_dataset
out = Path(sys.argv[1])
rows = daily_rows("ACC1", "C1", date(2026, 1, 1), 20)
write_dataset(out / "good", rows, dataset_id="tiny_valid")
write_dataset(out / "bad", rows, dataset_id="tiny_bad", manifest_overrides={"column_map": {"metric_date": DELETE}})
PY
)
out="$(cd backend && uv run anometrics data validate "$TMP/good/tiny_valid.yaml")"
expect_contains "CLI validates a good manifest" "$out" "OK: tiny_valid (1 accounts, 1 campaigns, 20 rows)"
set +e; out="$(cd backend && uv run anometrics data validate "$TMP/bad/tiny_bad.yaml" 2>&1)"; code=$?; set -e
expect_eq "CLI exit code for a bad manifest" "$code" "1"
expect_contains "CLI names the bad field" "$out" "column_map.metric_date"

echo "All PR-05 checks passed."
