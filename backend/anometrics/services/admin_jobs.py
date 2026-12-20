"""Admin-triggered jobs: resolve the request, refuse a busy account, hand over to the runner."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from anometrics.core.errors import AnometricsError
from anometrics.jobs import backfill as backfill_job
from anometrics.jobs.runner import BackfillSpec, JobRunner, PipelineSpec
from anometrics.repositories import accounts as accounts_repo
from anometrics.services.dashboard import NotFoundError
from anometrics.services.google_ads import has_active_accounts

_BUSY = "Another run is already in progress for this account."


def trigger_backfill(
    engine: Engine,
    runner: JobRunner,
    scope: Sequence[uuid.UUID],
    *,
    account_id: uuid.UUID,
    start: date,
    end: date,
    dry_run: bool,
    notify: bool,
) -> uuid.UUID:
    with Session(engine) as session:
        account = next(
            (a for a in accounts_repo.get_active_accounts(session) if a.id == account_id), None
        )
    if account is None or account.id not in scope:
        raise NotFoundError("account")  # same answer for "missing" and "not yours"
    backfill_job.validate_range(start, end)
    if backfill_job.is_busy(engine, account.id):
        raise AnometricsError(_BUSY, "JOB_ALREADY_RUNNING")
    return runner.run_backfill(BackfillSpec(account.external_id, start, end, dry_run, notify))


def trigger_pipeline(
    engine: Engine, runner: JobRunner, *, source: str, manifest: str | None
) -> uuid.UUID:
    path = Path(manifest) if manifest else None
    if source in ("dataset", "all") and path is not None and not path.is_file():
        raise AnometricsError(f"manifest {manifest!r} was not found", "VALIDATION_FAILED")

    # `all` runs the dataset pipeline (when a manifest is given) and the Google Ads one (when
    # there is an account), exactly as the command line does.
    kinds: list[str] = []
    if source in ("dataset", "all") and path is not None:
        kinds.append("dataset")
    if source == "google_ads" or (source == "all" and has_active_accounts(engine)):
        kinds.append("google_ads")
    if not kinds:
        raise AnometricsError("There is nothing to run for that source.", "VALIDATION_FAILED")

    with Session(engine) as session:
        sources = {"dataset" if k == "dataset" else "google_ads" for k in kinds}
        accounts = [a for a in accounts_repo.get_active_accounts(session) if a.source in sources]
    if any(backfill_job.is_busy(engine, account.id) for account in accounts):
        raise AnometricsError(_BUSY, "JOB_ALREADY_RUNNING")
    return runner.run_pipeline(PipelineSpec(tuple(kinds), path))
