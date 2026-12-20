"""Is the data fresh? (api-design §6.8)"""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from anometrics.api.deps import ClockDep, CurrentUserDep, SessionDep, SettingsDep
from anometrics.api.schemas.jobs import LatestRunOut, StatusOut
from anometrics.services import status as status_service

router = APIRouter(tags=["status"])


@router.get("/status", response_model=StatusOut)
def get_status(
    session: SessionDep, clock: ClockDep, settings: SettingsDep, _user: CurrentUserDep
) -> StatusOut:
    view = status_service.get_status(
        session, clock=clock, display_time_zone=settings.display_time_zone
    )
    return StatusOut(
        data_stale=view.data_stale,
        reason=view.reason,  # type: ignore[arg-type]
        message=view.message,
        last_success_at=view.last_success_at,
        latest_run=None
        if view.latest_run is None
        else LatestRunOut(
            id=uuid.UUID(view.latest_run.id),
            status=view.latest_run.status,
            error_code=view.latest_run.error_code,
        ),
    )
