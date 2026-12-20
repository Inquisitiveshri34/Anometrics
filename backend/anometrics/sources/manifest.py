"""Dataset manifest: parsing, validation (rules V1-V11) and a typed view.

Every path inside a manifest is relative to the manifest file's own folder.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path, PurePath
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from jsonschema import Draft202012Validator

from anometrics.core.rolling import is_rolling, resolve_rolling

MAX_ROW_ISSUES = 20
DEFAULT_DATE_FORMAT = "%Y-%m-%d"
REVEALED_COLUMNS = ("conv_revealed_d0", "conv_revealed_d1", "conv_revealed_d2", "conv_revealed_d3")
_OPTIONAL_NUMERIC = ("conversions", "conversion_value")


@dataclass(frozen=True)
class ManifestIssue:
    code: str
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.code} {self.path}: {self.message}"


class ManifestError(Exception):
    """Raised by `load_manifest` when the manifest has at least one issue."""

    def __init__(self, issues: list[ManifestIssue]) -> None:
        self.issues = issues
        super().__init__("\n".join(str(issue) for issue in issues))


@dataclass(frozen=True)
class Manifest:
    path: Path
    dataset_id: str
    source: str
    timezone: str
    currency: str
    money_unit: str
    date_range_start: date
    date_range_end: date
    column_map: dict[str, str]
    data_file: Path
    labels_file: Path | None
    injected_anomalies: list[dict[str, Any]]
    raw: dict[str, Any]
    date_format: str = DEFAULT_DATE_FORMAT
    delimiter: str = ","
    encoding: str = "utf-8"
    accounts: list[dict[str, Any]] = field(default_factory=list)


@lru_cache(maxsize=1)
def _schema_validator() -> Draft202012Validator:
    schema_path = Path(__file__).with_name("manifest.schema.json")
    return Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))


def _normalise_dates(value: Any) -> Any:
    """Turn YAML `date`/`datetime` objects into ISO strings, recursively."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _normalise_dates(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalise_dates(item) for item in value]
    return value


def _dotted(parts: Any) -> str:
    out = ""
    for part in parts:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def _join(parent: str, key: str) -> str:
    return f"{parent}.{key}" if parent else key


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _schema_issues(data: dict[str, Any]) -> list[ManifestIssue]:
    issues: list[ManifestIssue] = []
    seen: set[tuple[str, str]] = set()
    for error in sorted(
        _schema_validator().iter_errors(data), key=lambda e: list(map(str, e.path))
    ):
        parent = _dotted(error.absolute_path)
        if error.validator == "required" and isinstance(error.instance, dict):
            targets = [
                (_join(parent, key), f"required field '{key}' is missing")
                for key in error.validator_value
                if key not in error.instance
            ]
        else:
            targets = [(parent or "manifest", error.message)]
        for path, message in targets:
            if (path, message) not in seen:
                seen.add((path, message))
                issues.append(ManifestIssue("MANIFEST_SCHEMA", path, message))
    return issues


def _check_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False
    return True


def _value_issues(data: dict[str, Any]) -> list[ManifestIssue]:
    """V3, V4 and V10."""
    issues: list[ManifestIssue] = []
    if not _check_timezone(data["timezone"]):
        issues.append(
            ManifestIssue(
                "MANIFEST_VALUE", "timezone", f"'{data['timezone']}' is not an IANA time zone"
            )
        )
    for index, account in enumerate(data.get("accounts", [])):
        zone = account.get("timezone")
        if zone is not None and not _check_timezone(zone):
            issues.append(
                ManifestIssue(
                    "MANIFEST_VALUE",
                    f"accounts[{index}].timezone",
                    f"'{zone}' is not an IANA time zone",
                )
            )
    start = _parse_date(data["date_range"]["start"])
    end = _parse_date(data["date_range"]["end"])
    for key, parsed in (("start", start), ("end", end)):
        if parsed is None:
            issues.append(
                ManifestIssue(
                    "MANIFEST_VALUE",
                    f"date_range.{key}",
                    f"'{data['date_range'][key]}' is not a real calendar date",
                )
            )
    if start and end:
        if start > end:
            issues.append(
                ManifestIssue("MANIFEST_VALUE", "date_range", f"start {start} is after end {end}")
            )
        generator = data.get("generator")
        if generator and generator["days"] != (end - start).days + 1 and start <= end:
            issues.append(
                ManifestIssue(
                    "MANIFEST_VALUE",
                    "generator.days",
                    f"{generator['days']} days does not match date_range "
                    f"({(end - start).days + 1} days)",
                )
            )
    lag = (data.get("generator") or {}).get("lag_profile")
    if lag is not None and abs(sum(lag) - 1.0) > 0.001:
        issues.append(
            ManifestIssue(
                "MANIFEST_VALUE",
                "generator.lag_profile",
                f"values sum to {sum(lag):g}, expected 1 (±0.001)",
            )
        )
    return issues


def _data_file(manifest_path: Path, data: dict[str, Any]) -> Path:
    return Path((manifest_path.parent / data["file"]["path"]).resolve())


def _under_data_raw(path: Path) -> bool:
    parts = PurePath(path).parts
    return any(parts[i : i + 2] == ("data", "raw") for i in range(len(parts) - 1))


def _licence_issues(manifest_path: Path, data: dict[str, Any]) -> list[ManifestIssue]:
    """V11."""
    if data["licence"]["allows_redistribution"] or _under_data_raw(_data_file(manifest_path, data)):
        return []
    return [
        ManifestIssue(
            "LICENCE_RULE",
            "licence.allows_redistribution",
            "licence does not allow redistribution, so the data file must be under data/raw/ "
            "(ignored by Git)",
        )
    ]


def _parse_number(text: str) -> Decimal | None:
    try:
        number = Decimal(text.strip())
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _file_issues(
    manifest_path: Path, data: dict[str, Any], start: date, end: date
) -> tuple[list[ManifestIssue], set[tuple[str, str]] | None]:
    """V5-V8. Returns the issues and the (account, campaign) pairs seen in the CSV."""
    issues: list[ManifestIssue] = []
    csv_path = _data_file(manifest_path, data)
    if not csv_path.is_file():
        return [
            ManifestIssue("FILE_MISSING", "file.path", f"data file not found: {csv_path}")
        ], None

    expected = data.get("checksum_sha256")
    if expected:
        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        if digest != expected:
            issues.append(
                ManifestIssue(
                    "CHECKSUM_MISMATCH",
                    "checksum_sha256",
                    f"file has sha256 {digest}, manifest says {expected}",
                )
            )

    if data["file"].get("header", True) is False:
        issues.append(
            ManifestIssue(
                "MANIFEST_VALUE", "file.header", "files without a header row are not supported"
            )
        )
        return issues, None

    column_map: dict[str, str] = data["column_map"]
    delimiter = data["file"].get("delimiter", ",")
    date_format = data.get("date_format", DEFAULT_DATE_FORMAT)
    try:
        handle = csv_path.open("r", newline="", encoding=data["file"].get("encoding", "utf-8"))
    except LookupError:
        issues.append(
            ManifestIssue(
                "MANIFEST_VALUE", "file.encoding", f"unknown encoding '{data['file']['encoding']}'"
            )
        )
        return issues, None

    pairs: set[tuple[str, str]] = set()
    with handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        try:
            header = list(reader.fieldnames or [])
        except (UnicodeDecodeError, csv.Error) as exc:
            issues.append(ManifestIssue("ROW_INVALID", "file", f"cannot read the header: {exc}"))
            return issues, None
        missing = False
        for key, column in column_map.items():
            if column not in header:
                missing = True
                issues.append(
                    ManifestIssue(
                        "COLUMN_MISSING",
                        f"column_map.{key}",
                        f"column '{column}' is not in the CSV header ({', '.join(header)})",
                    )
                )
        if missing:
            return issues, None

        seen_at: dict[tuple[str, str, date], int] = {}
        row_issues = 0
        duplicate_issues = 0

        def report_row(line: int, message: str) -> None:
            nonlocal row_issues
            row_issues += 1
            if row_issues <= MAX_ROW_ISSUES:
                issues.append(ManifestIssue("ROW_INVALID", "file", f"line {line}: {message}"))

        try:
            for row in reader:
                line = reader.line_num
                problems: list[str] = []
                account = (row[column_map["account_external_id"]] or "").strip()
                campaign = (row[column_map["campaign_external_id"]] or "").strip()
                if not account:
                    problems.append(f"{column_map['account_external_id']} is empty")
                if not campaign:
                    problems.append(f"{column_map['campaign_external_id']} is empty")
                metric_date: date | None = None
                raw_date = (row[column_map["metric_date"]] or "").strip()
                try:
                    metric_date = datetime.strptime(raw_date, date_format).date()
                except ValueError:
                    problems.append(
                        f"{column_map['metric_date']} '{raw_date}' does not match {date_format}"
                    )
                if metric_date and not start <= metric_date <= end:
                    problems.append(f"date {metric_date} is outside date_range {start}..{end}")
                for key in ("impressions", "clicks", "cost", *_OPTIONAL_NUMERIC):
                    if key not in column_map:
                        continue
                    column = column_map[key]
                    text = row[column] or ""
                    if key in _OPTIONAL_NUMERIC and not text.strip():
                        continue
                    number = _parse_number(text)
                    if number is None:
                        problems.append(f"{column} '{text}' is not a number")
                    elif number < 0:
                        problems.append(f"{column} {text} is negative")
                    elif key in ("impressions", "clicks") and number != number.to_integral_value():
                        problems.append(f"{column} '{text}' is not a whole number")
                for problem in problems:
                    report_row(line, problem)
                if metric_date and account and campaign:
                    pairs.add((account, campaign))
                    key3 = (account, campaign, metric_date)
                    if key3 in seen_at:
                        duplicate_issues += 1
                        if duplicate_issues <= MAX_ROW_ISSUES:
                            issues.append(
                                ManifestIssue(
                                    "ROW_DUPLICATE",
                                    "file",
                                    f"line {line}: duplicate of line {seen_at[key3]} "
                                    f"({account}, {campaign}, {metric_date})",
                                )
                            )
                    else:
                        seen_at[key3] = line
        except (UnicodeDecodeError, csv.Error) as exc:
            issues.append(
                ManifestIssue("ROW_INVALID", "file", f"cannot read line {reader.line_num}: {exc}")
            )
        if row_issues > MAX_ROW_ISSUES:
            issues.append(
                ManifestIssue(
                    "ROW_INVALID",
                    "file",
                    f"{row_issues - MAX_ROW_ISSUES} more row problems not shown",
                )
            )
    return issues, pairs


def _generator_pairs(data: dict[str, Any]) -> set[tuple[str, str]] | None:
    accounts = (data.get("generator") or {}).get("accounts")
    if not accounts:
        return None
    return {
        (account["code"], campaign["code"])
        for account in accounts
        for campaign in account.get("campaigns", [])
    }


def _anomaly_issues(
    data: dict[str, Any], start: date, end: date, pairs: set[tuple[str, str]] | None
) -> list[ManifestIssue]:
    """V9."""
    issues: list[ManifestIssue] = []
    if data.get("injected_anomalies") and not data.get("labels_file"):
        issues.append(
            ManifestIssue(
                "ANOMALY_INVALID",
                "labels_file",
                "labels_file is required when injected_anomalies is not empty",
            )
        )
    ids: set[str] = set()
    accounts = {account for account, _ in pairs} if pairs is not None else None
    for index, anomaly in enumerate(data.get("injected_anomalies", [])):
        base = f"injected_anomalies[{index}]"
        if anomaly["id"] in ids:
            issues.append(
                ManifestIssue("ANOMALY_INVALID", f"{base}.id", f"duplicate id '{anomaly['id']}'")
            )
        ids.add(anomaly["id"])
        if accounts is not None and pairs is not None:
            if anomaly["account"] not in accounts:
                issues.append(
                    ManifestIssue(
                        "ANOMALY_INVALID",
                        f"{base}.account",
                        f"unknown account '{anomaly['account']}'",
                    )
                )
            elif (anomaly["account"], anomaly["campaign"]) not in pairs:
                issues.append(
                    ManifestIssue(
                        "ANOMALY_INVALID",
                        f"{base}.campaign",
                        f"unknown campaign '{anomaly['campaign']}' "
                        f"in account '{anomaly['account']}'",
                    )
                )
        first = _parse_date(anomaly["start"])
        if first is None:
            issues.append(
                ManifestIssue(
                    "ANOMALY_INVALID",
                    f"{base}.start",
                    f"'{anomaly['start']}' is not a real calendar date",
                )
            )
            continue
        if not start <= first <= end:
            relation = (
                f"is after date_range.end {end}"
                if first > end
                else f"is before date_range.start {start}"
            )
            issues.append(ManifestIssue("ANOMALY_INVALID", f"{base}.start", f"{first} {relation}"))
            continue
        last = first + timedelta(days=anomaly.get("duration_days", 1) - 1)
        if last > end:
            issues.append(
                ManifestIssue(
                    "ANOMALY_INVALID",
                    f"{base}.duration_days",
                    f"anomaly ends {last}, after date_range.end {end}",
                )
            )
    return issues


def _validate(
    path: Path, check_file: bool, today: date | None = None
) -> tuple[list[ManifestIssue], dict[str, Any] | None]:
    try:
        text = Path(path).read_text(encoding="utf-8")
        parsed = yaml.safe_load(text)
    except (OSError, UnicodeDecodeError) as exc:
        return [ManifestIssue("MANIFEST_PARSE", "manifest", f"cannot read {path}: {exc}")], None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        problem = getattr(exc, "problem", None) or str(exc)
        return [
            ManifestIssue("MANIFEST_PARSE", "manifest", f"invalid YAML{where}: {problem}")
        ], None
    if not isinstance(parsed, dict):
        return [ManifestIssue("MANIFEST_PARSE", "manifest", "top level must be a mapping")], None
    if "schema_version" in parsed and parsed["schema_version"] != 1:
        return [
            ManifestIssue(
                "MANIFEST_PARSE",
                "schema_version",
                f"unsupported schema_version {parsed['schema_version']!r}, expected 1",
            )
        ], None

    data: dict[str, Any] = _normalise_dates(parsed)
    if is_rolling(data):
        try:
            data = resolve_rolling(data, today or date.today())
        except ValueError as exc:
            return [ManifestIssue("MANIFEST_VALUE", "date_range", str(exc))], None
    issues = _schema_issues(data)
    if issues:
        return issues, None

    issues = _value_issues(data)
    start = _parse_date(data["date_range"]["start"])
    end = _parse_date(data["date_range"]["end"])
    pairs: set[tuple[str, str]] | None = _generator_pairs(data)
    if check_file and start and end and not any(i.path.startswith("date_range") for i in issues):
        file_issues, csv_pairs = _file_issues(Path(path), data, start, end)
        issues += file_issues
        if csv_pairs is not None:
            pairs = csv_pairs
    if start and end and start <= end:
        issues += _anomaly_issues(data, start, end, pairs)
    issues += _licence_issues(Path(path), data)
    return issues, data


def validate_manifest(
    path: Path, *, check_file: bool = True, today: date | None = None
) -> list[ManifestIssue]:
    """Run checks V1-V11 and return every issue found (empty list = valid).

    `today` resolves a rolling manifest (default: the local date); fixed manifests ignore it.
    """
    return _validate(Path(path), check_file, today)[0]


def load_manifest(path: Path, *, check_file: bool = True, today: date | None = None) -> Manifest:
    """Validate and return a typed manifest; raises `ManifestError` listing every issue."""
    path = Path(path)
    issues, data = _validate(path, check_file, today)
    if issues or data is None:
        raise ManifestError(issues)
    start = date.fromisoformat(data["date_range"]["start"])
    end = date.fromisoformat(data["date_range"]["end"])
    labels = data.get("labels_file")
    return Manifest(
        path=path,
        dataset_id=data["dataset_id"],
        source=data["source"],
        timezone=data["timezone"],
        currency=data["currency"],
        money_unit=data.get("money_unit", "units"),
        date_range_start=start,
        date_range_end=end,
        column_map=dict(data["column_map"]),
        data_file=_data_file(path, data),
        labels_file=(path.parent / labels).resolve() if labels else None,
        injected_anomalies=list(data.get("injected_anomalies", [])),
        raw=data,
        date_format=data.get("date_format", DEFAULT_DATE_FORMAT),
        delimiter=data["file"].get("delimiter", ","),
        encoding=data["file"].get("encoding", "utf-8"),
        accounts=list(data.get("accounts", [])),
    )


def extra_columns(manifest: Manifest) -> list[str]:
    """CSV columns that the manifest does not map (reported as a warning, never an error)."""
    with manifest.data_file.open("r", newline="", encoding=manifest.encoding) as handle:
        header = next(csv.reader(handle, delimiter=manifest.delimiter), [])
    known = set(manifest.column_map.values()) | set(REVEALED_COLUMNS)
    return [column for column in header if column not in known]


__all__ = [
    "Manifest",
    "ManifestError",
    "ManifestIssue",
    "extra_columns",
    "load_manifest",
    "validate_manifest",
]
