"""CloudRunJobRunner builds the Cloud Run Admin API request (no network)."""

from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from anometrics.core.config import Settings
from anometrics.core.errors import AnometricsError
from anometrics.jobs.runner import BackfillSpec, PipelineSpec
from anometrics.jobs.runner_cloud import CloudRunJobRunner

URL = "https://run.googleapis.com/v2/projects/demo-project/locations/asia-south1/jobs/anometrics-pipeline:run"


class FakeResponse:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code


class FakeSession:
    def __init__(self, response: FakeResponse | Exception) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, Any], float]] = []

    def post(self, url: str, *, json: dict[str, Any], timeout: float) -> FakeResponse:
        self.calls.append((url, json, timeout))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _runner(session: FakeSession, project: str = "demo-project") -> CloudRunJobRunner:
    settings = Settings(anometrics_env="ci", gcp_project=project)
    return CloudRunJobRunner(settings, lambda: session)


def _args(session: FakeSession) -> list[str]:
    url, body, _ = session.calls[0]
    assert url == URL
    (override,) = body["overrides"]["containerOverrides"]
    return override["args"]  # type: ignore[no-any-return]


def test_pipeline_for_google_ads_overrides_the_arguments() -> None:
    session = FakeSession(FakeResponse())
    run_id = _runner(session).run_pipeline(PipelineSpec(("google_ads",)))
    assert isinstance(run_id, uuid.UUID)
    assert _args(session) == ["pipeline", "--source", "google_ads"]


def test_pipeline_for_both_sources_is_all_with_the_manifest() -> None:
    session = FakeSession(FakeResponse())
    _runner(session).run_pipeline(PipelineSpec(("dataset", "google_ads"), Path("m.yaml")))
    assert _args(session) == ["pipeline", "--source", "all", "--manifest", "m.yaml"]


def test_backfill_arguments() -> None:
    session = FakeSession(FakeResponse())
    spec = BackfillSpec("123", date(2026, 1, 1), date(2026, 1, 9), dry_run=True, notify=False)
    _runner(session).run_backfill(spec)
    assert _args(session) == [
        "backfill", "--account", "123", "--from", "2026-01-01", "--to", "2026-01-09", "--dry-run",
    ]  # fmt: skip


def test_a_refusal_becomes_a_handled_error() -> None:
    session = FakeSession(FakeResponse(403))
    with pytest.raises(AnometricsError, match="403") as caught:
        _runner(session).run_pipeline(PipelineSpec(("google_ads",)))
    assert caught.value.code == "JOB_START_FAILED"


def test_a_network_failure_becomes_a_handled_error() -> None:
    session = FakeSession(ConnectionError("boom"))
    with pytest.raises(AnometricsError) as caught:
        _runner(session).run_pipeline(PipelineSpec(("google_ads",)))
    assert caught.value.code == "JOB_START_FAILED"


def test_missing_project_is_refused_before_any_request() -> None:
    session = FakeSession(FakeResponse())
    with pytest.raises(AnometricsError, match="GCP_PROJECT"):
        _runner(session, project="").run_pipeline(PipelineSpec(("google_ads",)))
    assert session.calls == []
