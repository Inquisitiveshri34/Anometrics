"""Write the generated CSV, its checksum and the labels; update the manifest in place."""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from anometrics.datagen.generator import GeneratedDataset, GeneratedRow
from anometrics.datagen.labels import label_rows, write_labels
from anometrics.datagen.lag import SNAPSHOTS
from anometrics.datagen.profiles import GeneratorError

REVEALED_COLUMNS = tuple(f"conv_revealed_d{k}" for k in range(SNAPSHOTS))


@dataclass(frozen=True, slots=True)
class WriteResult:
    csv_path: Path
    labels_path: Path | None
    rows: int
    anomalies: int
    checksum: str


def _money(value: float, unit: str) -> str:
    return str(round(value * 1_000_000)) if unit == "micros" else f"{value:.2f}"


def csv_header(manifest: dict[str, Any]) -> list[tuple[str, str]]:
    """(manifest field, CSV column) pairs in output order; absent optional fields are skipped."""
    cmap: dict[str, str] = manifest["column_map"]
    order = (
        "metric_date",
        "account_external_id",
        "campaign_external_id",
        "campaign_name",
        "campaign_status",
        "impressions",
        "clicks",
        "cost",
        "conversions",
        "conversion_value",
    )
    return [(field, cmap[field]) for field in order if field in cmap]


def _cell(row: GeneratedRow, field: str, date_format: str, unit: str) -> str:
    match field:
        case "metric_date":
            return row.metric_date.strftime(date_format)
        case "account_external_id":
            return row.account
        case "campaign_external_id":
            return row.campaign
        case "campaign_name":
            return row.campaign_name
        case "campaign_status":
            return row.campaign_status
        case "impressions":
            return str(row.impressions)
        case "clicks":
            return str(row.clicks)
        case "cost":
            return _money(row.cost, unit)
        case "conversions":
            return str(row.conversions)
        case "conversion_value":
            return _money(row.conversion_value, unit)
    raise GeneratorError(f"unsupported column_map field '{field}'")


def write_csv(dataset: GeneratedDataset, path: Path) -> str:
    """Write the CSV (sorted by account, campaign, date) and return its SHA-256."""
    manifest = dataset.manifest
    file_block = manifest.get("file") or {}
    date_format = manifest.get("date_format") or "%Y-%m-%d"
    unit = manifest.get("money_unit") or "units"
    header = csv_header(manifest)
    rows = sorted(dataset.rows, key=lambda r: (r.account, r.campaign, r.metric_date))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(
        "w", newline="", encoding=file_block.get("encoding", "utf-8")
    ) as handle:
        writer = csv.writer(
            handle, delimiter=file_block.get("delimiter", ","), lineterminator="\n"
        )
        writer.writerow([column for _, column in header] + list(REVEALED_COLUMNS))
        for row in rows:
            writer.writerow(
                [_cell(row, field, date_format, unit) for field, _ in header]
                + [f"{value:.2f}" for value in row.revealed]
            )
    return hashlib.sha256(path.read_bytes()).hexdigest()


_CHECKSUM_LINE = re.compile(r"^checksum_sha256:[^\n]*$", re.MULTILINE)


def write_checksum(manifest_path: Path, checksum: str) -> None:
    """Set `checksum_sha256` in the manifest, keeping comments, formatting and key order.

    An existing top-level line is replaced in place so the rest of the file stays byte-identical.
    A manifest without the key goes through ruamel.yaml's round-trip mode instead, which inserts
    it after `file` and keeps comments and key order.
    """
    text = manifest_path.read_text(encoding="utf-8")
    if _CHECKSUM_LINE.search(text):
        updated = _CHECKSUM_LINE.sub(f'checksum_sha256: "{checksum}"', text, count=1)
        manifest_path.write_text(updated, encoding="utf-8")
        return
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 100
    document = yaml.load(text)
    keys = list(document.keys())
    position = keys.index("file") + 1 if "file" in keys else len(keys)
    document.insert(position, "checksum_sha256", DoubleQuotedScalarString(checksum))
    with manifest_path.open("w", encoding="utf-8") as handle:
        yaml.dump(document, handle)


def write_dataset(dataset: GeneratedDataset, manifest_path: Path) -> WriteResult:
    """Write CSV + labels next to the manifest (paths are relative to it) and the checksum."""
    manifest = dataset.manifest
    base = manifest_path.parent
    csv_path = (base / manifest["file"]["path"]).resolve()
    checksum = write_csv(dataset, csv_path)

    labels_path: Path | None = None
    if manifest.get("labels_file"):
        labels_path = (base / manifest["labels_file"]).resolve()
        last_day = max(row.metric_date for row in dataset.rows)
        write_labels(labels_path, label_rows(dataset.anomalies, last_day))
    elif dataset.anomalies:
        raise GeneratorError("labels_file is required when injected_anomalies is not empty")

    write_checksum(manifest_path, checksum)
    return WriteResult(csv_path, labels_path, len(dataset.rows), len(dataset.anomalies), checksum)
