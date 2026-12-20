"""Starting jobs from the API in Google Cloud.

`CloudRunJobRunner` asks the Cloud Run Admin API (v2) to run the `anometrics-pipeline` job once,
with its arguments replaced (`pipeline --source …` or `backfill --account …`). The job container
is the same image as the API; only the command arguments differ (architecture §7.2).

Unlike `LocalRunner`, the run record is written by the job process itself, a little later, so
there is no run id to hand out when the request returns. The id returned here is a request id
only; the new run appears on the Jobs page as soon as the job starts.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Protocol

from anometrics.core.config import Settings
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.jobs.runner import BackfillSpec, PipelineSpec

_log = get_logger(__name__)
_API = "https://run.googleapis.com/v2"
_SCOPES = ("https://www.googleapis.com/auth/cloud-platform",)
_TIMEOUT_SECONDS = 20


class HttpSession(Protocol):
    """The part of `requests`-style sessions the runner uses (so tests can pass a fake)."""

    def post(self, url: str, *, json: dict[str, Any], timeout: float) -> Any: ...


def _authorized_session() -> HttpSession:
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(scopes=list(_SCOPES))
    return AuthorizedSession(credentials)  # type: ignore[no-untyped-call]


class CloudRunJobRunner:
    """Runs the pipeline job with argument overrides."""

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], HttpSession] = _authorized_session,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory

    @property
    def run_url(self) -> str:
        s = self._settings
        if not s.gcp_project:
            raise AnometricsError("GCP_PROJECT is not set.", "JOB_START_FAILED")
        return (
            f"{_API}/projects/{s.gcp_project}/locations/{s.gcp_region}"
            f"/jobs/{s.cloud_run_pipeline_job}:run"
        )

    def run_pipeline(self, spec: PipelineSpec) -> uuid.UUID:
        source = "all" if len(spec.kinds) > 1 else spec.kinds[0]
        args = ["pipeline", "--source", source]
        if spec.manifest is not None:
            args += ["--manifest", str(spec.manifest)]
        return self._start(args)

    def run_backfill(self, spec: BackfillSpec) -> uuid.UUID:
        args = [
            "backfill",
            "--account",
            spec.account_external_id,
            "--from",
            spec.start.isoformat(),
            "--to",
            spec.end.isoformat(),
        ]
        if spec.dry_run:
            args.append("--dry-run")
        if spec.notify:
            args.append("--notify")
        return self._start(args)

    def _start(self, args: list[str]) -> uuid.UUID:
        body = {"overrides": {"containerOverrides": [{"args": args}]}}
        try:
            response = self._session_factory().post(
                self.run_url, json=body, timeout=_TIMEOUT_SECONDS
            )
        except AnometricsError:
            raise
        except Exception as exc:
            _log.error("cloud job request failed", error=type(exc).__name__)
            raise AnometricsError(
                "Could not reach Google Cloud to start the job.", "JOB_START_FAILED"
            ) from exc
        if response.status_code >= 400:
            _log.error("cloud job refused", status=response.status_code)
            raise AnometricsError(
                f"Google Cloud refused to start the job (HTTP {response.status_code}).",
                "JOB_START_FAILED",
            )
        return uuid.uuid4()
