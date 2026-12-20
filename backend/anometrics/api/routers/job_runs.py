"""Job runs: the Jobs page (api-design §6.8)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from anometrics.api.deps import ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.jobs import JobRunDetail, JobRunItem
from anometrics.services import job_runs as job_runs_service
from anometrics.services.job_runs import RunRow

router = APIRouter(prefix="/job-runs", tags=["job-runs"])

JobType = Annotated[
    str | None,
    Query(pattern="^(pipeline|ingest|detect|notify|backfill|evaluate)$"),
]
Status = Annotated[str | None, Query(pattern="^(running|succeeded|partial|failed|skipped_locked)$")]


def _item(row: RunRow) -> JobRunItem:
    data = {name: getattr(row, name) for name in JobRunItem.model_fields}
    data["error_message"] = job_runs_service.safe_error_message(row)
    return JobRunItem(**data)


@router.get("", response_model=Page[JobRunItem])
def list_job_runs(
    session: SessionDep,
    scope: ScopeDep,
    paging: PageDep,
    job_type: JobType = None,
    status: Status = None,
) -> Page[JobRunItem]:
    rows, total = job_runs_service.list_runs(
        session,
        scope,
        job_type=job_type,
        status=status,
        page=paging.page,
        page_size=paging.page_size,
    )
    return Page[JobRunItem](
        items=[_item(row) for row in rows],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.get("/{run_id}", response_model=JobRunDetail)
def get_job_run(run_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> JobRunDetail:
    run, children = job_runs_service.get_run(session, scope, run_id)
    return JobRunDetail(**_item(run).model_dump(), children=[_item(c) for c in children])
