"""Write results.csv, results.md and the experiment-log entry."""

from __future__ import annotations

import csv
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from anometrics.evaluation.metrics import by_metric
from anometrics.evaluation.replay import DatasetEvaluation

COLUMNS = (
    "dataset_id",
    "checksum",
    "commit",
    "method",
    "window_days",
    "threshold",
    "zero_conv_min_baseline",
    "precision",
    "recall_all",
    "recall_major",
    "f1",
    "median_delay_days",
    "false_alarms_per_campaign_month",
    "severity_agreement",
    "user_false_positives",
)
BREAKDOWN_COLUMNS = (
    "dataset_id",
    "method",
    "window_days",
    "threshold",
    "zero_conv_min_baseline",
    "metric",
    "detections",
    "true_positives",
    "precision",
    "severity_checked",
    "severity_agreement",
)


def git_commit(repo: Path) -> str:
    try:
        out = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _fmt(value: float | None) -> str:
    return "" if value is None else f"{value:.4f}"


def rows_for(evaluation: DatasetEvaluation, commit: str) -> list[dict[str, str]]:
    rows = []
    for item in evaluation.points:
        m, p = item.metrics, item.point
        rows.append(
            {
                "dataset_id": evaluation.manifest.dataset_id,
                "checksum": str(evaluation.manifest.raw.get("checksum_sha256", "")),
                "commit": commit,
                "method": p.method,
                "window_days": str(p.window_days),
                "threshold": str(p.threshold),
                "zero_conv_min_baseline": str(p.zero_conv_min_baseline),
                "precision": _fmt(m.precision),
                "recall_all": _fmt(m.recall_all),
                "recall_major": _fmt(m.recall_major),
                "f1": _fmt(m.f1),
                "median_delay_days": _fmt(m.median_delay_days),
                "false_alarms_per_campaign_month": _fmt(m.false_alarms_per_campaign_month),
                "severity_agreement": _fmt(m.severity_agreement),
                "user_false_positives": str(m.user_false_positives),
            }
        )
    return rows


def write_report(
    evaluation: DatasetEvaluation, out: Path, *, repo: Path, grid: str
) -> list[dict[str, str]]:
    out.mkdir(parents=True, exist_ok=True)
    commit = git_commit(repo)
    rows = rows_for(evaluation, commit)
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    breakdown: list[dict[str, str]] = []
    for item in evaluation.points:
        for row in by_metric(item.result, evaluation.labels):
            breakdown.append(
                {
                    "dataset_id": evaluation.manifest.dataset_id,
                    "method": item.point.method,
                    "window_days": str(item.point.window_days),
                    "threshold": str(item.point.threshold),
                    "zero_conv_min_baseline": str(item.point.zero_conv_min_baseline),
                    "metric": row.metric,
                    "detections": str(row.detections),
                    "true_positives": str(row.true_positives),
                    "precision": _fmt(row.precision),
                    "severity_checked": str(row.severity_checked),
                    "severity_agreement": _fmt(row.severity_agreement),
                }
            )
    with (out / "results_by_metric.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=BREAKDOWN_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(breakdown)

    fp = evaluation.points[0].metrics.user_false_positives if evaluation.points else 0
    lines = [
        f"# Evaluation results: {evaluation.manifest.dataset_id}",
        "",
        f"Checksum `{rows[0]['checksum'] if rows else ''}` · commit `{commit}` · grid `{grid}`",
        "",
        "| " + " | ".join(COLUMNS[3:]) + " |",
        "| " + " | ".join("---" for _ in COLUMNS[3:]) + " |",
    ]
    lines += ["| " + " | ".join(row[c] for c in COLUMNS[3:]) + " |" for row in rows]
    lines += ["", f"User-marked false positives: {fp}", ""]
    (out / "results.md").write_text("\n".join(lines), encoding="utf-8")
    return rows


def append_experiment_log(
    log: Path, evaluation: DatasetEvaluation, *, grid: str, out: Path, commit: str
) -> None:
    """One entry per run; the timestamp is the only non-reproducible part and it lives here."""
    best = max(
        evaluation.points,
        key=lambda p: (p.metrics.f1 or 0.0, -p.metrics.false_alarms_per_campaign_month),
        default=None,
    )
    log.parent.mkdir(parents=True, exist_ok=True)
    if not log.exists():
        log.write_text(
            "# Experiment log\n\nOne entry per `anometrics evaluate` run.\n", encoding="utf-8"
        )
    entry = [
        "",
        f"## {datetime.now(UTC):%Y-%m-%d %H:%M} UTC · {evaluation.manifest.dataset_id} "
        f"· grid `{grid}`",
        "",
        f"- Commit: `{commit}`; checksum: `{evaluation.manifest.raw.get('checksum_sha256', '')}`",
        f"- Grid points: {len(evaluation.points)}; results: `{out}`",
    ]
    if best is not None:
        p, m = best.point, best.metrics
        entry.append(
            f"- Best F1 {_fmt(m.f1)}: {p.method}, W={p.window_days}, threshold {p.threshold}, "
            f"zero_conv_min_baseline {p.zero_conv_min_baseline}"
        )
    with log.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(entry) + "\n")
