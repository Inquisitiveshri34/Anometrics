"""The signed-in user's in-app notifications and the unread badge."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from anometrics.api.deps import ClockDep, CurrentUserDep, ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.notifications import NotificationItem, UnreadCount
from anometrics.services import alerts as alerts_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationItem])
def list_notifications(
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    paging: PageDep,
    unread: Annotated[bool, Query(description="Only notifications not yet read")] = False,
) -> Page[NotificationItem]:
    rows, total = alerts_service.list_notifications(
        session, scope, user.id, unread=unread, page=paging.page, page_size=paging.page_size
    )
    return Page[NotificationItem](
        items=[NotificationItem.model_validate(row, from_attributes=True) for row in rows],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(session: SessionDep, scope: ScopeDep, user: CurrentUserDep) -> UnreadCount:
    return UnreadCount(count=alerts_service.unread_count(session, scope, user.id))


@router.post("/{notification_id}/read", status_code=204)
def mark_read(
    notification_id: uuid.UUID,
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    clock: ClockDep,
) -> Response:
    alerts_service.mark_notification_read(session, scope, user.id, notification_id, clock=clock)
    return Response(status_code=204)
