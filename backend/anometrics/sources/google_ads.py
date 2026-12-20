"""Google Ads source: read-only (`Search` / `SearchStream`), OAuth2, retries with backoff.

Never sends a developer token (retired in 2026) and never calls a mutate method.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, TypeVar

from google.auth.exceptions import GoogleAuthError, RefreshError

from anometrics.core.config import Settings
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.core.money import to_micros
from anometrics.sources.backoff import BackoffPolicy
from anometrics.sources.base import AccountInfo, CampaignInfo, MetricRow
from anometrics.sources.gaql import CAMPAIGNS_QUERY, CUSTOMER_QUERY, daily_metrics_query
from anometrics.sources.google_ads_errors import (
    AccountStopped,
    Decision,
    RunStopped,
    classify,
    error_kind,
    retry_delay_seconds,
)
from anometrics.sources.google_ads_fake import FakeGoogleAdsService

T = TypeVar("T")
_log = get_logger(__name__)
_FOUR_PLACES = Decimal("0.0001")
_CAMPAIGN_STATUSES = {"ENABLED", "PAUSED", "REMOVED"}
MAX_ATTEMPTS = 5

# What people read for each stop code. Fixed texts: nothing from the exception goes in, so a
# credential can never end up in a run record or on the console.
_MESSAGES = {
    "QUOTA_EXHAUSTED": "Google Ads daily quota is used up; the account will be retried next run.",
    "AUTH_FAILED": (
        "Google Ads rejected the credentials (expired or revoked refresh token?). "
        "Check the GOOGLE_ADS_* settings."
    ),
    "ACCOUNT_NOT_ACCESSIBLE": (
        "This Google Ads customer is not accessible with the configured login customer ID."
    ),
    "QUERY_ERROR": "Google Ads rejected the query (this is a bug in Anometrics).",
    "API_VERSION_UNSUPPORTED": "The pinned Google Ads API version is no longer supported.",
    "RATE_LIMITED": f"Google Ads kept rate-limiting the request after {MAX_ATTEMPTS} attempts.",
}


def map_metric_row(row: Any, account_external_id: str) -> MetricRow:
    """One `campaign` x `segments.date` result row -> `MetricRow`."""
    metrics = row.metrics
    return MetricRow(
        account_external_id=account_external_id,
        campaign_external_id=str(row.campaign.id),
        metric_date=date.fromisoformat(str(row.segments.date)),
        impressions=int(metrics.impressions),
        clicks=int(metrics.clicks),
        cost_micros=int(metrics.cost_micros),
        conversions=Decimal(str(metrics.conversions)).quantize(_FOUR_PLACES),
        conversion_value_micros=to_micros(metrics.conversions_value),
    )


def _enum_name(value: Any) -> str:
    return str(getattr(value, "name", value))


def _load_dotenv_credentials() -> None:
    """Make GOOGLE_ADS_* from `.env` visible to the client library, which reads `os.environ`."""
    from dotenv import dotenv_values

    for path in (Path(".env"), Path("..") / ".env"):
        if path.is_file():
            for key, value in dotenv_values(path).items():
                if key.startswith("GOOGLE_ADS_") and value:
                    os.environ.setdefault(key, value)
            return


def _build_service(settings: Settings) -> Any:
    if settings.google_ads_fake:
        if settings.anometrics_env == "cloud":
            raise AnometricsError(
                "ANOMETRICS_GOOGLE_ADS_FAKE is not allowed in cloud", "SOURCE_ERROR"
            )
        return FakeGoogleAdsService.from_file(settings.google_ads_fake)

    return build_client(settings).get_service("GoogleAdsService")


def build_client(settings: Settings) -> Any:
    """The real `GoogleAdsClient`, configured from the environment / `.env` only (no network)."""
    from google.ads.googleads.client import GoogleAdsClient

    _load_dotenv_credentials()
    os.environ.setdefault("GOOGLE_ADS_USE_PROTO_PLUS", "true")
    os.environ.pop("GOOGLE_ADS_DEVELOPER_TOKEN", None)  # the API ignores it now: never send one
    try:
        return GoogleAdsClient.load_from_env(version=settings.google_ads_api_version)
    except RefreshError:  # the library refreshes the access token while building the client
        raise AnometricsError(_MESSAGES["AUTH_FAILED"], "AUTH_FAILED") from None
    except GoogleAuthError:  # e.g. Google's sign-in endpoint is unreachable
        raise AnometricsError(
            "Could not get a Google Ads access token (is Google reachable?).", "SOURCE_ERROR"
        ) from None
    except ValueError as exc:  # missing credentials or an unknown API version
        raise AnometricsError(
            "Google Ads is not configured: set GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET and "
            "GOOGLE_ADS_REFRESH_TOKEN, and check ANOMETRICS_GOOGLE_ADS_API_VERSION.",
            "AUTH_FAILED",
        ) from exc


class GoogleAdsSource:
    name = "google_ads"

    def __init__(
        self,
        settings: Settings,
        *,
        accounts: Callable[[], list[AccountInfo]] | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        """`accounts` supplies the accounts to ingest (the active `google_ads` rows); the source
        itself never touches the database."""
        self._service = _build_service(settings)
        self._accounts = accounts or (lambda: [])
        self._retry = BackoffPolicy(
            base=settings.backoff_base_seconds, max_attempts=MAX_ATTEMPTS, sleeper=sleeper
        )

    # -- SourceAdapter ---------------------------------------------------------------------------

    def list_accounts(self) -> list[AccountInfo]:
        return self._accounts()

    def list_campaigns(self, account: AccountInfo) -> list[CampaignInfo]:
        rows = self._run(
            account.external_id,
            lambda: list(
                self._service.search(customer_id=account.external_id, query=CAMPAIGNS_QUERY)
            ),
        )
        return [
            CampaignInfo(
                external_id=str(row.campaign.id),
                name=row.campaign.name,
                status=_status(row.campaign.status),
                channel_type=_enum_name(row.campaign.advertising_channel_type),
            )
            for row in rows
        ]

    def fetch_daily_metrics(
        self, account: AccountInfo, start: date, end: date
    ) -> Iterator[MetricRow]:
        query = daily_metrics_query(start, end)

        def stream() -> list[MetricRow]:
            # Materialised per attempt: a stream that breaks half-way is retried as a whole.
            rows: list[MetricRow] = []
            for batch in self._service.search_stream(customer_id=account.external_id, query=query):
                rows.extend(map_metric_row(r, account.external_id) for r in batch.results)
            return rows

        return iter(self._run(account.external_id, stream))

    def earliest_date(self, account: AccountInfo) -> date | None:
        return None  # Google Ads has no cheap "first day with data"; the job uses its default

    # -- account metadata ------------------------------------------------------------------------

    def fetch_account(self, customer_id: str) -> AccountInfo:
        """Name, currency and time zone of a client account; manager accounts are rejected."""
        rows = self._run(
            customer_id,
            lambda: list(self._service.search(customer_id=customer_id, query=CUSTOMER_QUERY)),
        )
        if not rows:
            raise AccountStopped(_MESSAGES["ACCOUNT_NOT_ACCESSIBLE"], "ACCOUNT_NOT_ACCESSIBLE")
        customer = rows[0].customer
        if customer.manager:
            raise AnometricsError(
                f"Customer {customer_id} is a manager account. Add one of its client accounts "
                "instead: metrics can only be read from client accounts.",
                "MANAGER_ACCOUNT",
            )
        return AccountInfo(
            external_id=str(customer.id),
            name=customer.descriptive_name,
            currency_code=customer.currency_code,
            time_zone=customer.time_zone,
        )

    def refresh_account(self, account: AccountInfo) -> AccountInfo:
        """Current metadata of an already known account (called by the ingest job)."""
        return self.fetch_account(account.external_id)

    # -- retries and error handling --------------------------------------------------------------

    @staticmethod
    def _decide(exc: Exception) -> Decision:
        if isinstance(exc, AnometricsError):
            return Decision("stop_account", exc.code)  # ours already: never retried
        return classify(error_kind(exc))

    def _run(self, customer_id: str, fn: Callable[[], T]) -> T:
        try:
            return self._retry.call(fn, self._decide, retry_delay_seconds)
        except AnometricsError:
            raise
        except Exception as exc:
            kind = error_kind(exc)
            decision = classify(kind)
            _log.warning(
                "google ads call failed",
                customer_id=customer_id,
                kind=kind,
                request_id=getattr(exc, "request_id", None),
            )
            if decision.action == "retry":
                raise AccountStopped(_MESSAGES["RATE_LIMITED"], "RATE_LIMITED") from None
            code = decision.code or "SOURCE_ERROR"
            message = _MESSAGES.get(code, f"Google Ads request failed ({kind}).")
            error_type = RunStopped if decision.action == "stop_run" else AccountStopped
            raise error_type(message, code) from None


def _status(value: Any) -> str:
    name = _enum_name(value)
    return name if name in _CAMPAIGN_STATUSES else "UNKNOWN"


__all__ = ["GoogleAdsSource", "map_metric_row"]
