"""Administrator-only job triggers (api-design §6.9).

They return at once; the run shows up on the Jobs page.
"""

from __future__ import annotations

from fastapi import APIRouter

from anometrics.api.deps import AdminDep, EngineDep, JobRunnerDep, ScopeDep
from anometrics.api.schemas.jobs import BackfillRequest, PipelineRequest, RunAccepted
from anometrics.services import admin_jobs

router = APIRouter(prefix="/admin/jobs", tags=["admin"])


@router.post("/pipeline", status_code=202, response_model=RunAccepted)
def start_pipeline(
    body: PipelineRequest, _admin: AdminDep, engine: EngineDep, runner: JobRunnerDep
) -> RunAccepted:
    run_id = admin_jobs.trigger_pipeline(engine, runner, source=body.source, manifest=body.manifest)
    return RunAccepted(run_id=run_id)


@router.post("/backfill", status_code=202, response_model=RunAccepted)
def start_backfill(
    body: BackfillRequest,
    _admin: AdminDep,
    scope: ScopeDep,
    engine: EngineDep,
    runner: JobRunnerDep,
) -> RunAccepted:
    run_id = admin_jobs.trigger_backfill(
        engine,
        runner,
        scope,
        account_id=body.account_id,
        start=body.from_,
        end=body.to,
        dry_run=body.dry_run,
        notify=body.notify,
    )
    return RunAccepted(run_id=run_id)
