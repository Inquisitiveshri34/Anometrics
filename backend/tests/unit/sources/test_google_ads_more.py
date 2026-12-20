"""PR-21 additional tests: error shapes, campaign sync, manager accounts, paging, run stops."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import grpc
import pytest
from google.ads.googleads.errors import GoogleAdsException
from google.ads.googleads.v26.errors.types.errors import (
    ErrorCode,
    ErrorDetails,
    GoogleAdsError,
    GoogleAdsFailure,
    QuotaErrorDetails,
)
from google.ads.googleads.v26.errors.types.quota_error import QuotaErrorEnum
from google.auth.exceptions import RefreshError

from anometrics.core.errors import AnometricsError
from anometrics.sources.base import AccountInfo
from anometrics.sources.google_ads import GoogleAdsSource
from anometrics.sources.google_ads_errors import (
    AccountStopped,
    RunStopped,
    classify,
    error_kind,
    retry_delay_seconds,
)
from anometrics.sources.google_ads_fake import FakeGoogleAdsError
from tests.helpers.db import reset_app_caches

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "google_ads"
CUSTOMER = "1234567890"
OTHER = "2222222222"
ACCOUNT = AccountInfo(CUSTOMER, "Test Client", "INR", "Asia/Kolkata")


def _exception(error_code: ErrorCode, details: ErrorDetails | None = None) -> GoogleAdsException:
    failure = GoogleAdsFailure(errors=[GoogleAdsError(error_code=error_code, details=details)])
    return GoogleAdsException(error=None, call=None, failure=failure, request_id="req-1")  # type: ignore[arg-type]


class _RpcError(grpc.RpcError):
    def __init__(self, status: grpc.StatusCode) -> None:
        self._status = status

    def code(self) -> grpc.StatusCode:
        return self._status


@pytest.fixture
def script(tmp_path, monkeypatch):
    """Point the source at a fake script: a fixture file name or a dict."""

    def use(source, **changes):
        data = json.loads((FIXTURES / source).read_text()) if isinstance(source, str) else source
        data.update(changes)
        path = tmp_path / "fake.json"
        path.write_text(json.dumps(data))
        monkeypatch.setenv("ANOMETRICS_GOOGLE_ADS_FAKE", str(path))
        monkeypatch.setenv("ANOMETRICS_BACKOFF_BASE_SECONDS", "0")
        reset_app_caches()
        return data

    yield use
    reset_app_caches()


def _source(accounts=None) -> GoogleAdsSource:
    from anometrics.core.config import get_settings

    return GoogleAdsSource(get_settings(), accounts=accounts)


# -- error_kind on real library shapes ----------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        (ErrorCode(quota_error=QuotaErrorEnum.QuotaError.RESOURCE_EXHAUSTED), "RESOURCE_EXHAUSTED"),
        (
            ErrorCode(quota_error=QuotaErrorEnum.QuotaError.RESOURCE_TEMPORARILY_EXHAUSTED),
            "RESOURCE_TEMPORARILY_EXHAUSTED",
        ),
        (ErrorCode(authentication_error=2), "AUTHENTICATION_ERROR"),
        (ErrorCode(authorization_error=2), "AUTHORIZATION_ERROR"),
        (ErrorCode(query_error=2), "QUERY_ERROR"),
    ],
)
def test_error_kind_of_google_ads_exception(code, kind):
    assert error_kind(_exception(code)) == kind


def test_error_kind_of_other_library_exceptions():
    assert error_kind(RefreshError("invalid_grant")) == "AUTHENTICATION_ERROR"
    assert error_kind(_RpcError(grpc.StatusCode.UNAVAILABLE)) == "UNAVAILABLE"
    assert error_kind(_RpcError(grpc.StatusCode.DEADLINE_EXCEEDED)) == "DEADLINE_EXCEEDED"
    assert error_kind(_RpcError(grpc.StatusCode.UNAUTHENTICATED)) == "AUTHENTICATION_ERROR"
    assert error_kind(_RpcError(grpc.StatusCode.UNIMPLEMENTED)) == "UNSUPPORTED_VERSION"
    assert error_kind(FakeGoogleAdsError("QUERY_ERROR")) == "QUERY_ERROR"
    assert error_kind(ValueError("boom")) == "OTHER"
    assert classify(error_kind(ValueError("boom"))).code == "SOURCE_ERROR"


def test_error_kind_with_minimal_stand_ins():
    failure = SimpleNamespace(
        errors=[
            SimpleNamespace(
                error_code=SimpleNamespace(quota_error=None, query_error=SimpleNamespace(name="X"))
            )
        ]
    )
    assert error_kind(SimpleNamespace(failure=failure)) == "QUERY_ERROR"


def test_server_retry_delay_is_read_from_quota_details():
    details = ErrorDetails(quota_error_details=QuotaErrorDetails(retry_delay=timedelta(seconds=30)))
    code = ErrorCode(quota_error=QuotaErrorEnum.QuotaError.RESOURCE_TEMPORARILY_EXHAUSTED)
    assert retry_delay_seconds(_exception(code, details)) == 30.0
    assert retry_delay_seconds(_exception(code)) is None
    assert retry_delay_seconds(FakeGoogleAdsError("UNAVAILABLE", retry_delay=7)) == 7.0


# -- the source against the fake ----------------------------------------------------------------


def test_manager_account_is_detected(script):
    data = json.loads((FIXTURES / "two_customers.json").read_text())
    data["customers"][CUSTOMER]["manager"] = True
    script(data)
    with pytest.raises(AnometricsError) as caught:
        _source().fetch_account(CUSTOMER)
    assert caught.value.code == "MANAGER_ACCOUNT"


def test_metadata_search_reads_every_page(script):
    script("many_campaigns.json")
    campaigns = _source().list_campaigns(ACCOUNT)
    assert [c.external_id for c in campaigns] == ["1", "2", "3", "4", "5"]
    assert {c.channel_type for c in campaigns} == {"SEARCH"}


def test_unknown_campaign_status_becomes_unknown(script):
    data = json.loads((FIXTURES / "many_campaigns.json").read_text())
    data["campaigns"][CUSTOMER][0]["status"] = "UNSPECIFIED"
    script(data)
    assert _source().list_campaigns(ACCOUNT)[0].status == "UNKNOWN"


def test_removed_campaigns_are_not_listed(script):
    data = json.loads((FIXTURES / "many_campaigns.json").read_text())
    data["campaigns"][CUSTOMER][0]["status"] = "REMOVED"
    script(data)
    assert len(_source().list_campaigns(ACCOUNT)) == 4


def test_retries_are_exhausted_as_rate_limited(script):
    script(
        "two_customers.json", errors={CUSTOMER: {"search": ["RESOURCE_TEMPORARILY_EXHAUSTED"] * 5}}
    )
    sleeps: list[float] = []
    from anometrics.core.config import get_settings

    source = GoogleAdsSource(get_settings(), sleeper=sleeps.append)
    with pytest.raises(AccountStopped) as caught:
        source.fetch_account(CUSTOMER)
    assert caught.value.code == "RATE_LIMITED" and len(sleeps) == 4


def test_unsupported_version_stops_the_run(script):
    script("two_customers.json", errors={CUSTOMER: {"search": ["UNSUPPORTED_VERSION"]}})
    with pytest.raises(RunStopped) as caught:
        _source().fetch_account(CUSTOMER)
    assert caught.value.code == "API_VERSION_UNSUPPORTED"


def test_unknown_error_is_a_source_error_without_leaking_its_text(script):
    script("two_customers.json", errors={CUSTOMER: {"search": ["SOMETHING_NEW"]}})
    with pytest.raises(AccountStopped) as caught:
        _source().fetch_account(CUSTOMER)
    assert caught.value.code == "SOURCE_ERROR"


def test_metrics_outside_the_range_are_not_returned(script):
    script("two_customers.json")
    from datetime import date

    source = _source()
    assert list(source.fetch_daily_metrics(ACCOUNT, date(2026, 1, 3), date(2026, 1, 4))) == []
    assert len(list(source.fetch_daily_metrics(ACCOUNT, date(2026, 1, 2), date(2026, 1, 2)))) == 1


def test_earliest_date_is_unknown(script):
    script("two_customers.json")
    assert _source().earliest_date(ACCOUNT) is None


def test_customer_ids_are_normalised_and_validated():
    from anometrics.services.google_ads import normalize_customer_id

    assert normalize_customer_id("123-456-7890") == "1234567890"
    with pytest.raises(AnometricsError):
        normalize_customer_id("12345")


# -- through the CLI and the database -----------------------------------------------------------


def _children(sql):
    return {
        r["external_id"]: r
        for r in sql(
            "SELECT a.external_id, j.status, j.error_code FROM job_runs j "
            "JOIN accounts a ON a.id = j.account_id WHERE j.job_type='ingest'"
        )
    }


@pytest.mark.integration
def test_campaign_sync_updates_names_and_status(script, cli, sql):
    script("two_customers.json")
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04")
    assert sql("SELECT name, status FROM campaigns")[0] == {"name": "Brand", "status": "ENABLED"}

    data = json.loads((FIXTURES / "two_customers.json").read_text())
    data["campaigns"][CUSTOMER][0].update(name="Brand (renamed)", status="PAUSED")
    data["customers"][CUSTOMER]["descriptive_name"] = "Renamed Client"
    script(data)
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-05")
    assert sql("SELECT name, status FROM campaigns")[0] == {
        "name": "Brand (renamed)",
        "status": "PAUSED",
    }
    assert sql("SELECT name FROM accounts")[0]["name"] == "Renamed Client"


@pytest.mark.integration
def test_ingest_account_option_limits_to_one_customer(script, cli, sql):
    script("two_customers.json")
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("accounts", "add", "--google-ads", OTHER)
    cli("ingest", "--source", "google_ads", "--account", OTHER, "--as-of", "2026-01-04")
    assert set(_children(sql)) == {OTHER}
    cli(
        "ingest",
        "--source",
        "google_ads",
        "--account",
        "9999999999",
        "--as-of",
        "2026-01-04",
        expect_exit=1,
    )


@pytest.mark.integration
def test_unsupported_version_fails_the_whole_run(script, cli, sql):
    script("two_customers.json")
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("accounts", "add", "--google-ads", OTHER)
    script("two_customers.json", errors={CUSTOMER: {"search": ["UNSUPPORTED_VERSION"]}})
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04", expect_exit=1)
    parent = sql(
        "SELECT status, error_code FROM job_runs WHERE job_type='ingest' AND account_id IS NULL"
    )[0]
    assert parent == {"status": "failed", "error_code": "API_VERSION_UNSUPPORTED"}
    assert set(_children(sql)) == {CUSTOMER}  # the second account was never tried


@pytest.mark.integration
def test_exhausted_retries_fail_the_account_as_rate_limited(script, cli, sql):
    script("two_customers.json")
    cli("accounts", "add", "--google-ads", CUSTOMER)
    script("two_customers.json", errors={CUSTOMER: {"search_stream": ["UNAVAILABLE"] * 5}})
    cli("ingest", "--source", "google_ads", "--as-of", "2026-01-04", expect_exit=1)
    assert _children(sql)[CUSTOMER]["error_code"] == "RATE_LIMITED"


@pytest.mark.integration
def test_pipeline_runs_for_google_ads(script, cli, sql):
    script("two_customers.json")
    cli("accounts", "add", "--google-ads", CUSTOMER)
    cli("pipeline", "--source", "google_ads", "--as-of", "2026-01-04")
    assert sql("SELECT status FROM job_runs WHERE job_type='pipeline'")[0]["status"] == "succeeded"
    cli("pipeline", "--source", "all", "--as-of", "2026-01-04")


@pytest.mark.integration
def test_accounts_add_rejects_a_malformed_id(script, cli):
    script("two_customers.json")
    result = cli("accounts", "add", "--google-ads", "abc", expect_exit=1)
    assert "INVALID_CUSTOMER_ID" in result.output


@pytest.fixture
def no_google_ads(monkeypatch):
    """No fake script and no credentials: what a fresh local, CI or demo environment looks like."""
    for name in (
        "ANOMETRICS_GOOGLE_ADS_FAKE",
        "GOOGLE_ADS_CLIENT_ID",
        "GOOGLE_ADS_CLIENT_SECRET",
        "GOOGLE_ADS_REFRESH_TOKEN",
        "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(Path(__file__).parent)  # so no .env is picked up
    reset_app_caches()
    yield
    reset_app_caches()


@pytest.mark.integration
def test_pipeline_all_skips_google_ads_without_accounts_or_credentials(no_google_ads, cli, sql):
    result = cli("pipeline", "--source", "all")
    assert result.exit_code == 0
    skipped = [line for line in result.output.splitlines() if "skipping google_ads" in line]
    assert len(skipped) == 1 and "info" in skipped[0]
    assert sql("SELECT count(*) AS n FROM job_runs")[0]["n"] == 0


@pytest.mark.integration
def test_pipeline_all_still_runs_the_dataset_when_google_ads_is_skipped(
    no_google_ads, cli, sql, tmp_path
):
    from tests.helpers.mini import prepare_mini

    manifest = prepare_mini(tmp_path)
    cli("pipeline", "--source", "all", "--manifest", manifest, "--as-of", "2026-02-15")
    sources = {r["source"] for r in sql("SELECT source FROM job_runs WHERE job_type='pipeline'")}
    assert sources == {"dataset"}


@pytest.mark.integration
def test_pipeline_google_ads_alone_still_reports_missing_credentials(no_google_ads, cli):
    result = cli("pipeline", "--source", "google_ads", expect_exit=1)
    assert "AUTH_FAILED" in result.output


# -- the real client configuration (built, never used: no network) ------------------------------


@pytest.fixture
def no_token_refresh(monkeypatch):
    """The library refreshes the OAuth access token while building the client: stub that call."""
    from google.ads.googleads import oauth2

    monkeypatch.setattr(oauth2.InstalledAppCredentials, "refresh", lambda self, request: None)


def _credentials(monkeypatch, **extra):
    for key, value in {
        "GOOGLE_ADS_CLIENT_ID": "client-id-abc.apps.googleusercontent.com",
        "GOOGLE_ADS_CLIENT_SECRET": "client-secret-value-456",
        "GOOGLE_ADS_REFRESH_TOKEN": "refresh-token-value-789",
        **extra,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("ANOMETRICS_GOOGLE_ADS_FAKE", raising=False)
    monkeypatch.chdir(Path(__file__).parent)  # no .env
    reset_app_caches()


def test_revoked_refresh_token_is_auth_failed_and_not_printed(monkeypatch, capsys):
    from google.ads.googleads import oauth2

    from anometrics.core.config import get_settings
    from anometrics.sources.google_ads import build_client

    def revoked(self, request):
        raise RefreshError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr(oauth2.InstalledAppCredentials, "refresh", revoked)
    _credentials(monkeypatch)
    with pytest.raises(AnometricsError) as caught:
        build_client(get_settings())
    assert caught.value.code == "AUTH_FAILED"
    shown = str(caught.value) + capsys.readouterr().out
    assert "refresh-token-value-789" not in shown and "client-secret-value-456" not in shown
    reset_app_caches()


def test_real_client_is_configured_from_settings_without_a_developer_token(
    monkeypatch, capsys, no_token_refresh
):
    from anometrics.core.config import get_settings
    from anometrics.sources.google_ads import build_client

    secrets = {
        "GOOGLE_ADS_CLIENT_ID": "client-id-abc.apps.googleusercontent.com",
        "GOOGLE_ADS_CLIENT_SECRET": "client-secret-value-456",
        "GOOGLE_ADS_REFRESH_TOKEN": "refresh-token-value-789",
        "GOOGLE_ADS_LOGIN_CUSTOMER_ID": "9876543210",
        # an old setup may still export one: the adapter must not send it
        "GOOGLE_ADS_DEVELOPER_TOKEN": "stale-developer-token-000",
    }
    for key, value in secrets.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("ANOMETRICS_GOOGLE_ADS_API_VERSION", "v26")
    monkeypatch.delenv("ANOMETRICS_GOOGLE_ADS_FAKE", raising=False)
    monkeypatch.chdir(Path(__file__).parent)  # no .env
    reset_app_caches()

    client = build_client(get_settings())

    assert client.login_customer_id == "9876543210"
    assert client.developer_token is None  # Google retired developer tokens on 2026-09-09
    assert client.version == "v26"
    assert client.credentials.refresh_token == "refresh-token-value-789"
    assert client.credentials.client_id == "client-id-abc.apps.googleusercontent.com"
    from google.ads.googleads.client import _augment_rest_metadata

    headers = dict(_augment_rest_metadata(client, []))  # what every request would carry
    assert "developer-token" not in headers
    assert headers["login-customer-id"] == "9876543210"
    output = capsys.readouterr()
    for value in secrets.values():
        assert value not in output.out + output.err
    reset_app_caches()


def test_real_client_without_credentials_fails_with_a_readable_error(monkeypatch, no_token_refresh):
    from anometrics.core.config import get_settings
    from anometrics.sources.google_ads import build_client

    for key in ("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("ANOMETRICS_GOOGLE_ADS_FAKE", raising=False)
    monkeypatch.chdir(Path(__file__).parent)
    reset_app_caches()
    with pytest.raises(AnometricsError) as caught:
        build_client(get_settings())
    assert caught.value.code == "AUTH_FAILED"
    reset_app_caches()
