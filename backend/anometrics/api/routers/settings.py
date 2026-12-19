"""Per-account detection and alert settings with their change history."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from anometrics.api.deps import ClockDep, CurrentUserDep, ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.settings import SettingsHistoryItem, SettingsIn, SettingsOut
from anometrics.services import settings as settings_service

router = APIRouter(prefix="/accounts/{account_id}/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings(account_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> SettingsOut:
    return SettingsOut.model_validate(settings_service.get_settings(session, scope, account_id))


@router.put("", response_model=SettingsOut)
def put_settings(
    account_id: uuid.UUID,
    body: SettingsIn,
    session: SessionDep,
    scope: ScopeDep,
    user: CurrentUserDep,
    clock: ClockDep,
) -> SettingsOut:
    return SettingsOut.model_validate(
        settings_service.update_settings(
            session, scope, account_id, body.to_columns(), user_id=user.id, clock=clock
        )
    )


@router.get("/history", response_model=Page[SettingsHistoryItem])
def get_history(
    account_id: uuid.UUID, session: SessionDep, scope: ScopeDep, paging: PageDep
) -> Page[SettingsHistoryItem]:
    rows, total = settings_service.list_history(
        session, scope, account_id, page=paging.page, page_size=paging.page_size
    )
    return Page[SettingsHistoryItem](
        items=[SettingsHistoryItem.model_validate(r, from_attributes=True) for r in rows],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )
