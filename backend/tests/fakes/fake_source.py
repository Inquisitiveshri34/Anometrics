"""A scripted `SourceAdapter` for tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

from anometrics.sources.base import AccountInfo, CampaignInfo, MetricRow


class FakeSource:
    name = "dataset"

    def __init__(
        self,
        accounts: list[AccountInfo],
        campaigns: dict[str, list[CampaignInfo]],
        rows: list[MetricRow],
        *,
        errors: dict[str, Exception] | None = None,
    ) -> None:
        self.accounts = accounts
        self.campaigns = campaigns
        self.rows = rows
        self.errors = errors or {}

    def list_accounts(self) -> list[AccountInfo]:
        return list(self.accounts)

    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]:
        return list(self.campaigns.get(account.external_id, []))

    def fetch_daily_metrics(
        self, account: AccountInfo, start: date, end: date
    ) -> Iterator[MetricRow]:
        error = self.errors.get(account.external_id)
        if error is not None:
            raise error
        for row in self.rows:
            if row.account_external_id == account.external_id and start <= row.metric_date <= end:
                yield row

    def earliest_date(self, account: AccountInfo) -> date | None:
        dates = [r.metric_date for r in self.rows if r.account_external_id == account.external_id]
        return min(dates) if dates else None
