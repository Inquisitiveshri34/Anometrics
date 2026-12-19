"""Ground-truth labels file (spec §7.1): one row per anomaly x expected metric."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

from anometrics.datagen.injection import affected_days

LABEL_COLUMNS = (
    "anomaly_id",
    "account",
    "campaign",
    "metric",
    "type",
    "start_date",
    "end_date",
    "expected_severity",
)


def label_rows(anomalies: Iterable[Mapping[str, Any]], last_day: date) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for anomaly in anomalies:
        first, last = affected_days(anomaly, last_day)
        for metric in anomaly["expected_metrics"]:
            rows.append(
                {
                    "anomaly_id": str(anomaly["id"]),
                    "account": str(anomaly["account"]),
                    "campaign": str(anomaly["campaign"]),
                    "metric": str(metric),
                    "type": str(anomaly["type"]),
                    "start_date": first.isoformat(),
                    "end_date": last.isoformat(),
                    "expected_severity": str(anomaly.get("expected_severity") or ""),
                }
            )
    return rows


def write_labels(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LABEL_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
