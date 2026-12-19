"""Source-adapter contract: plain data types and the protocol every data source implements."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True, slots=True)
class AccountInfo:
    external_id: str
    name: str
    currency_code: str
    time_zone: str


@dataclass(frozen=True, slots=True)
class CampaignInfo:
    external_id: str
    name: str
    status: str  # ENABLED | PAUSED | REMOVED | UNKNOWN
    channel_type: str | None = None


@dataclass(frozen=True, slots=True)
class MetricRow:
    account_external_id: str
    campaign_external_id: str
    metric_date: date
    impressions: int
    clicks: int
    cost_micros: int
    conversions: Decimal  # quantised to 4 decimal places
    conversion_value_micros: int


class SourceAdapter(Protocol):
    name: str  # "dataset" | "google_ads"

    def list_accounts(self) -> list[AccountInfo]: ...

    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]: ...

    def fetch_daily_metrics(
        self, account: AccountInfo, start: date, end: date
    ) -> Iterator[MetricRow]: ...

    def earliest_date(self, account: AccountInfo) -> date | None: ...
