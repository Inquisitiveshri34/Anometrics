"""Campaign details and the daily series with its baseline band."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from anometrics.api.deps import ClockDep, ScopeDep, SessionDep
from anometrics.api.schemas.campaigns import CampaignOut
from anometrics.api.schemas.series import SeriesOut
from anometrics.detect import Metric
from anometrics.services import dashboard

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> CampaignOut:
    return CampaignOut.model_validate(
        dashboard.get_campaign(session, scope, campaign_id), from_attributes=True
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
