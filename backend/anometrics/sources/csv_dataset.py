"""CSV dataset source: serves the rows of a manifest-described CSV through `SourceAdapter`."""

from __future__ import annotations

import csv
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from anometrics.core.money import to_micros
from anometrics.sources.base import AccountInfo, CampaignInfo, MetricRow
from anometrics.sources.manifest import REVEALED_COLUMNS, Manifest, extra_columns, load_manifest

_FOUR_PLACES = Decimal("0.0001")


@dataclass(frozen=True, slots=True)
class _Row:
    line: int
    metric: MetricRow
    campaign_name: str | None
    campaign_status: str | None


def _decimal(text: str | None) -> Decimal:
    return Decimal(text.strip()) if text and text.strip() else Decimal(0)


class CsvDatasetSource:
    name = "dataset"

    def __init__(self, manifest_path: Path, *, as_of: date | None = None) -> None:
        self.manifest: Manifest = load_manifest(Path(manifest_path), today=as_of)
        self.as_of = as_of
        extras = extra_columns(self.manifest)
        if extras:
            warnings.warn(
                f"{self.manifest.dataset_id}: CSV columns ignored (not in column_map): "
                f"{', '.join(extras)}",
                stacklevel=2,
            )
        self._rows: list[_Row] = self._read_visible_rows()
        self._accounts: list[AccountInfo] = self._build_accounts()

    # -- loading ---------------------------------------------------------------------------------

    def _read_visible_rows(self) -> list[_Row]:
        manifest = self.manifest
        cmap = manifest.column_map
        rows: list[_Row] = []
        with manifest.data_file.open("r", newline="", encoding=manifest.encoding) as handle:
            reader = csv.DictReader(handle, delimiter=manifest.delimiter)
            use_revealed = self.as_of is not None and all(
                column in (reader.fieldnames or []) for column in REVEALED_COLUMNS
            )
            for record in reader:
                metric_date = datetime.strptime(
                    record[cmap["metric_date"]].strip(), manifest.date_format
                ).date()
                if self.as_of is not None and metric_date >= self.as_of:
                    continue
                if use_revealed and self.as_of is not None:
                    lag = min(3, (self.as_of - metric_date).days - 1)
                    conversions_text = record[f"conv_revealed_d{lag}"]
                else:
                    conversions_text = (
                        record[cmap["conversions"]] if "conversions" in cmap else None
                    )
                rows.append(
                    _Row(
                        line=reader.line_num,
                        metric=MetricRow(
                            account_external_id=record[cmap["account_external_id"]].strip(),
                            campaign_external_id=record[cmap["campaign_external_id"]].strip(),
                            metric_date=metric_date,
                            impressions=int(_decimal(record[cmap["impressions"]])),
                            clicks=int(_decimal(record[cmap["clicks"]])),
                            cost_micros=self._money(record[cmap["cost"]]),
                            conversions=_decimal(conversions_text).quantize(
                                _FOUR_PLACES, rounding=ROUND_HALF_EVEN
                            ),
                            conversion_value_micros=(
                                self._money(record[cmap["conversion_value"]])
                                if "conversion_value" in cmap
                                else 0
                            ),
                        ),
                        campaign_name=(
                            record[cmap["campaign_name"]].strip()
                            if "campaign_name" in cmap
                            else None
                        ),
                        campaign_status=(
                            record[cmap["campaign_status"]].strip()
                            if "campaign_status" in cmap
                            else None
                        ),
                    )
                )
        return rows

    def _money(self, text: str | None) -> int:
        amount = _decimal(text)
        if self.manifest.money_unit == "micros":
            return int(amount)
        return to_micros(amount)

    def _build_accounts(self) -> list[AccountInfo]:
        overrides = {entry["code"]: entry for entry in self.manifest.accounts}
        codes: list[str] = []
        with self.manifest.data_file.open(
            "r", newline="", encoding=self.manifest.encoding
        ) as handle:
            column = self.manifest.column_map["account_external_id"]
            for record in csv.DictReader(handle, delimiter=self.manifest.delimiter):
                code = record[column].strip()
                if code not in codes:
                    codes.append(code)
        return [
            AccountInfo(
                external_id=code,
                name=overrides.get(code, {}).get("name") or code,
                currency_code=overrides.get(code, {}).get("currency") or self.manifest.currency,
                time_zone=overrides.get(code, {}).get("timezone") or self.manifest.timezone,
            )
            for code in codes
        ]

    # -- SourceAdapter ---------------------------------------------------------------------------

    def list_accounts(self) -> list[AccountInfo]:
        return list(self._accounts)

    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]:
        """Campaigns with at least one visible row; name/status come from the most recent row."""
        latest: dict[str, _Row] = {}
        for row in self._rows:
            metric = row.metric
            if metric.account_external_id != account.external_id:
                continue
            current = latest.get(metric.campaign_external_id)
            if current is None or metric.metric_date >= current.metric.metric_date:
                latest[metric.campaign_external_id] = row
        return [
            CampaignInfo(
                external_id=code,
                name=row.campaign_name or code,
                status=row.campaign_status or "ENABLED",
            )
            for code, row in latest.items()
        ]

    def fetch_daily_metrics(
        self, account: AccountInfo, start: date, end: date
    ) -> Iterator[MetricRow]:
        selected = [
            row.metric
            for row in self._rows
            if row.metric.account_external_id == account.external_id
            and start <= row.metric.metric_date <= end
        ]
        selected.sort(key=lambda m: (m.metric_date, m.campaign_external_id))
        yield from selected

    def earliest_date(self, account: AccountInfo) -> date | None:
        dates = [
            row.metric.metric_date
            for row in self._rows
            if row.metric.account_external_id == account.external_id
        ]
        return min(dates) if dates else None
