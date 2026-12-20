"""Starting jobs on behalf of the API.

`JobRunner` is the seam between "an admin asked for a run" and "something runs it". Locally the
work runs in a FastAPI background task of the API process (`LocalRunner`); `CloudRunJobRunner`
(`runner_cloud.py`) starts a Cloud Run job instead. `LocalRunner` creates the run record first, so
the caller can return its id at once; in the cloud the job process creates it a moment later.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from fastapi import BackgroundTasks
from sqlalchemy import Engine

from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger
from anometrics.jobs.pipeline import PipelineJob, record_failed_run

_log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PipelineSpec:
    kinds: tuple[str, ...]  # `dataset` and/or `google_ads`, already resolved from `all`
    manifest: Path | None = None


@dataclass(frozen=True, slots=True)
class BackfillSpec:
    account_external_id: str
    start: date
    end: date
    dry_run: bool
    notify: bool


class JobRunner(Protocol):
    def run_pipeline(self, spec: PipelineSpec) -> uuid.UUID:
        """Start the pipeline(s) and return the id of the first run record."""
        ...

    def run_backfill(self, spec: BackfillSpec) -> uuid.UUID:
        """Start a backfill and return its run id."""
        ...


class LocalRunner:
    """Runs jobs in the API process, after the response has been sent."""

    def __init__(self, tasks: BackgroundTasks, engine: Engine) -> None:
        self._tasks = tasks
        self._engine = engine

    def run_pipeline(self, spec: PipelineSpec) -> uuid.UUID:
        from anometrics.services.sources import build_source

        jobs: list[tuple[PipelineJob | None, uuid.UUID]] = []
        for kind in spec.kinds:
            try:
                adapter, dataset_id = build_source(kind, spec.manifest, None, self._engine)
            except AnometricsError as exc:
                failed = record_failed_run(
                    self._engine,
                    job_type="pipeline",
                    source=kind,
                    trigger="api",
                    error_code=exc.code,
                    error_message=exc.message,
                )
                jobs.append((None, failed))  # already finished; the id is still handed out
                continue
            job = PipelineJob(adapter, self._engine, trigger="api", dataset_id=dataset_id)
            jobs.append((job, job.start()))
        self._tasks.add_task(_run_pipelines, jobs)
        return jobs[0][1]

    def run_backfill(self, spec: BackfillSpec) -> uuid.UUID:
        from anometrics.jobs.backfill import find_account, start_run

        account = find_account(self._engine, spec.account_external_id)
        run_id = start_run(self._engine, account, spec.start, spec.end, trigger="api")
        self._tasks.add_task(_run_backfill, self._engine, spec, run_id)
        return run_id


def _run_pipelines(jobs: list[tuple[PipelineJob | None, uuid.UUID]]) -> None:
    for job, run_id in jobs:
        if job is None:
            continue
        try:
            job.run(run_id=run_id)
        except Exception as exc:  # the run record already holds the failure
            _log.error("admin pipeline failed", run_id=str(run_id), error=str(exc))


def _run_backfill(engine: Engine, spec: BackfillSpec, run_id: uuid.UUID) -> None:
    from anometrics.jobs.backfill import backfill

    try:
        backfill(
            spec.account_external_id,
            spec.start,
            spec.end,
            dry_run=spec.dry_run,
            notify=spec.notify,
            engine=engine,
            trigger="api",
            run_id=run_id,
        )
    except Exception as exc:  # the run record already holds the failure
        _log.error("admin backfill failed", run_id=str(run_id), error=str(exc))
