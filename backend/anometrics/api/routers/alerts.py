"""Alert list and detail."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from anometrics.api.deps import ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.alerts import AlertDetail, AlertListItem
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


@router.get("/{alert_id}", response_model=AlertDetail)
def get_alert(alert_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> AlertDetail:
    return AlertDetail.model_validate(
        alerts_service.get_alert(session, scope, alert_id), from_attributes=True
    )
