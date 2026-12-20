"""Job run list and detail for the Jobs page (api-design §6.8)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.orm import Session

from anometrics.repositories import jobs as jobs_repo
from anometrics.repositories.jobs import RunRow
from anometrics.services.dashboard import NotFoundError

# Codes for unexpected failures carry whatever text the exception had; that never reaches a user.
_GENERIC_CODES = frozenset(
    {"PIPELINE_FAILED", "INGEST_FAILED", "DETECT_FAILED", "NOTIFY_FAILED", "BACKFILL_FAILED"}
)
__all__ = ["RunRow", "get_run", "list_runs", "safe_error_message"]

GENERIC_ERROR_MESSAGE = "The run failed unexpectedly. The server log has the details."


def safe_error_message(row: RunRow) -> str | None:
    if row.error_message is None:
        return None
    return GENERIC_ERROR_MESSAGE if row.error_code in _GENERIC_CODES else row.error_message


def list_runs(
    session: Session,
    scope: Sequence[uuid.UUID],
    *,
    job_type: str | None,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[RunRow], int]:
    return jobs_repo.list_parent_runs(
        session,
        scope,
        job_type=job_type,
        status=status,
        limit=page_size,
        offset=(page - 1) * page_size,
    )


def get_run(
    session: Session, scope: Sequence[uuid.UUID], run_id: uuid.UUID
) -> tuple[RunRow, list[RunRow]]:
    run = jobs_repo.get_visible_run(session, scope, run_id)
    if run is None:
        raise NotFoundError("job run")
    return run, jobs_repo.list_descendants(session, scope, run_id)
