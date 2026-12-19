"""Alert list and detail."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from anometrics.api.deps import ClockDep, CurrentUserDep, ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.alerts import (
    AlertDetail,
    AlertListItem,
    BulkFailureOut,
    BulkStatusRequest,
    BulkStatusResponse,
    StatusChangeRequest,
)
from anometrics.detect import Metric
from anometrics.services import alerts as alerts_service
from anometrics.services.alerts import AlertFilters

router = APIRouter(prefix="/alerts", tags=["alerts"])

Severity = Literal["critical", "warning", "info"]
Status = Literal["open", "acknowledged", "dismissed", "false_positive", "retracted"]
Sort = Literal["-metric_date", "severity", "-created_at"]


@router.get("", response_model=Page[AlertListItem])
def list_alerts(
    session: SessionDep,
    scope: ScopeDep,
    paging: PageDep,
    account_id: Annotated[list[uuid.UUID] | None, Query(description="Repeatable")] = None,
    campaign_id: Annotated[uuid.UUID | None, Query()] = None,
    metric: Annotated[
        list[Metric] | None, Query(description="Repeatable; matches any active anomaly")
    ] = None,
    severity: Annotated[list[Severity] | None, Query(description="Repeatable")] = None,
    status: Annotated[
        list[Status] | None,
        Query(description="Repeatable; default is every status except retracted"),
    ] = None,
    from_: Annotated[date | None, Query(alias="from", description="First metric_date")] = None,
    to: Annotated[date | None, Query(description="Last metric_date")] = None,
    muted: Annotated[bool | None, Query()] = None,
    sort: Annotated[Sort, Query()] = "-metric_date",
) -> Page[AlertListItem]:
    filters = AlertFilters(
        account_ids=account_id or (),
        campaign_id=campaign_id,
        metrics=[m.value for m in metric or ()],
        severities=severity or (),
        statuses=status or (),
        start=from_,
        end=to,
        muted=muted,
    )
    items, total = alerts_service.list_alerts(
        session, scope, filters, sort, page=paging.page, page_size=paging.page_size
    )
    return Page[AlertListItem](
        items=[AlertListItem.model_validate(item, from_attributes=True) for item in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.post("/bulk-status", response_model=BulkStatusResponse)
def bulk_status(
    body: BulkStatusRequest,
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    clock: ClockDep,
) -> BulkStatusResponse:
    result = alerts_service.bulk_change_status(
        session, scope, body.alert_ids, body.status, body.note, user_id=user.id, clock=clock
    )
    return BulkStatusResponse(
        updated=result.updated,
        failed=[BulkFailureOut(id=alert_id, code=code) for alert_id, code in result.failed],
    )


@router.get("/{alert_id}", response_model=AlertDetail)
def get_alert(alert_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> AlertDetail:
    return AlertDetail.model_validate(
        alerts_service.get_alert(session, scope, alert_id), from_attributes=True
    )


@router.patch("/{alert_id}", response_model=AlertDetail)
def change_status(
    alert_id: uuid.UUID,
    body: StatusChangeRequest,
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    clock: ClockDep,
) -> AlertDetail:
    view = alerts_service.change_status(
        session, scope, alert_id, body.status, body.note, user_id=user.id, clock=clock
    )
    return AlertDetail.model_validate(view, from_attributes=True)
