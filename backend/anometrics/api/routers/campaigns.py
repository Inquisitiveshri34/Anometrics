"""Campaign details and the daily series with its baseline band."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from anometrics.api.deps import ClockDep, CurrentUserDep, ScopeDep, SessionDep
from anometrics.api.schemas.campaigns import CampaignOut
from anometrics.api.schemas.mutes import MuteCreate, MuteOut
from anometrics.api.schemas.series import SeriesOut
from anometrics.detect import Metric
from anometrics.services import alerts as alerts_service
from anometrics.services import dashboard

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(
    campaign_id: uuid.UUID, session: SessionDep, scope: ScopeDep, clock: ClockDep
) -> CampaignOut:
    return CampaignOut.model_validate(
        dashboard.get_campaign(session, scope, campaign_id, clock=clock), from_attributes=True
    )


@router.get("/{campaign_id}/series", response_model=SeriesOut)
def get_series(
    campaign_id: uuid.UUID,
    session: SessionDep,
    scope: ScopeDep,
    clock: ClockDep,
    metric: Annotated[Metric, Query(description="One of the eight metrics")],
    from_: Annotated[date | None, Query(alias="from", description="First day")] = None,
    to: Annotated[date | None, Query(description="Last day")] = None,
) -> SeriesOut:
    view = dashboard.get_series(session, scope, campaign_id, metric, from_, to, clock=clock)
    return SeriesOut.model_validate(view, from_attributes=True)


@router.post("/{campaign_id}/mutes", response_model=MuteOut, status_code=201)
def create_mute(
    campaign_id: uuid.UUID,
    body: MuteCreate,
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    clock: ClockDep,
) -> MuteOut:
    mute = alerts_service.mute_campaign(
        session, scope, campaign_id, body.days, body.reason, user_id=user.id, clock=clock
    )
    return MuteOut.model_validate(mute, from_attributes=True)


@router.delete("/{campaign_id}/mutes/{mute_id}", status_code=204)
def end_mute(
    campaign_id: uuid.UUID,
    mute_id: uuid.UUID,
    session: SessionDep,
    scope: ScopeDep,
    clock: ClockDep,
) -> Response:
    alerts_service.end_mute(session, scope, campaign_id, mute_id, clock=clock)
    return Response(status_code=204)
