"""Build small CSV datasets + manifests for tests."""
from __future__ import annotations

import csv
import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

VARIATION = (1.00, 1.04, 0.97, 1.02, 0.99, 1.03, 0.96)
COLUMNS = ["date", "account", "campaign", "campaign_name", "campaign_status",
           "impr", "clicks", "spend", "conv", "revenue"]
DELETE = object()


def daily_rows(account: str, campaign: str, start: date, days: int, *,
               impressions: int = 10_000, clicks: int = 400, spend: float = 3880.0,
               conv: float = 12.0, revenue: float = 21_600.0, name: str | None = None,
               status: str = "ENABLED", overrides: dict[date, dict[str, Any]] | None = None,
               skip: set[date] | None = None) -> list[dict[str, Any]]:
    """Deterministic daily rows with a small repeating variation (so spread > 0)."""
    rows: list[dict[str, Any]] = []
    for i in range(days):
        day = start + timedelta(days=i)
        if skip and day in skip:
            continue
        f = VARIATION[i % len(VARIATION)]
        row: dict[str, Any] = {
            "date": day.isoformat(), "account": account, "campaign": campaign,
            "campaign_name": name or campaign, "campaign_status": status,
            "impr": round(impressions * f), "clicks": round(clicks * f),
            "spend": round(spend * f, 2), "conv": round(conv * f, 2),
            "revenue": round(revenue * f, 2),
        }
        if overrides and day in overrides:
            row.update(overrides[day])
        rows.append(row)
    return rows


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    for key, value in changes.items():
        if value is DELETE:
            base.pop(key, None)
        elif isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def write_dataset(directory: Path, rows: list[dict[str, Any]], *, dataset_id: str = "test_dataset",
                  timezone: str = "Asia/Kolkata", currency: str = "INR",
                  injected_anomalies: list[dict[str, Any]] | None = None,
                  extra_columns: list[str] | None = None,
                  manifest_overrides: dict[str, Any] | None = None) -> Path:
    """Write <dataset_id>.csv and <dataset_id>.yaml into `directory`; return the manifest path."""
    directory.mkdir(parents=True, exist_ok=True)
    csv_path = directory / f"{dataset_id}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS + list(extra_columns or []),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    dates = sorted(str(r["date"]) for r in rows)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "dataset_id": dataset_id,
        "title": f"Test dataset {dataset_id}",
        "description": "Built by tests/helpers/datasets.py",
        "source": "public",
        "origin": {"publisher": "anometrics-tests", "url": "https://example.com/anometrics-tests",
                   "retrieved_on": dates[0], "citation": "Test fixture"},
        "licence": {"name": "generated", "url": None, "allows_redistribution": True,
                    "notes": "test fixture"},
        "file": {"path": csv_path.name, "format": "csv", "delimiter": ",",
                 "encoding": "utf-8", "header": True},
        "checksum_sha256": sha256_of(csv_path),
        "date_range": {"start": dates[0], "end": dates[-1]},
        "timezone": timezone,
        "currency": currency,
        "money_unit": "units",
        "column_map": {
            "metric_date": "date", "account_external_id": "account",
            "campaign_external_id": "campaign", "campaign_name": "campaign_name",
            "campaign_status": "campaign_status", "impressions": "impr", "clicks": "clicks",
            "cost": "spend", "conversions": "conv", "conversion_value": "revenue",
        },
        "injected_anomalies": injected_anomalies or [],
    }
    if manifest_overrides:
        _merge(manifest, manifest_overrides)
    manifest_path = directory / f"{dataset_id}.yaml"
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return manifest_path
