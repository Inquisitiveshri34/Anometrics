"""Accounts, KPI cards and the campaign table."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from anometrics.api.deps import ClockDep, ScopeDep, SessionDep
from anometrics.api.pagination import Page, PageDep
from anometrics.api.schemas.accounts import AccountOut
from anometrics.api.schemas.campaigns import CampaignRowOut
from anometrics.api.schemas.kpis import KpisOut
from anometrics.services import dashboard

router = APIRouter(prefix="/accounts", tags=["accounts"])

FromDate = Annotated[date | None, Query(alias="from", description="First day, YYYY-MM-DD")]
ToDate = Annotated[date | None, Query(description="Last day, YYYY-MM-DD")]


@router.get("", response_model=Page[AccountOut])
def list_accounts(session: SessionDep, scope: ScopeDep, paging: PageDep) -> Page[AccountOut]:
    items, total = dashboard.list_accounts(
        session, scope, page=paging.page, page_size=paging.page_size
    )
    return Page[AccountOut](
        items=[AccountOut.model_validate(item, from_attributes=True) for item in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.get("/{account_id}", response_model=AccountOut)
def get_account(account_id: uuid.UUID, session: SessionDep, scope: ScopeDep) -> AccountOut:
    return AccountOut.model_validate(
        dashboard.get_account(session, scope, account_id), from_attributes=True
    )


@router.get("/{account_id}/kpis", response_model=KpisOut)
def get_kpis(
    account_id: uuid.UUID,
    session: SessionDep,
    scope: ScopeDep,
    clock: ClockDep,
    from_: FromDate = None,
    to: ToDate = None,
) -> KpisOut:
    view = dashboard.get_kpis(session, scope, account_id, from_, to, clock=clock)
    return KpisOut.model_validate(view, from_attributes=True)


@router.get("/{account_id}/campaigns", response_model=Page[CampaignRowOut])
def list_campaigns(
    account_id: uuid.UUID,
    session: SessionDep,
    scope: ScopeDep,
    clock: ClockDep,
    paging: PageDep,
    from_: FromDate = None,
    to: ToDate = None,
    status: Annotated[Literal["ENABLED", "PAUSED", "REMOVED", "UNKNOWN"] | None, Query()] = None,
) -> Page[CampaignRowOut]:
    items, total = dashboard.list_campaigns(
        session,
        scope,
        account_id,
        from_,
        to,
        status,
        page=paging.page,
        page_size=paging.page_size,
        clock=clock,
    )
    return Page[CampaignRowOut](
        items=[CampaignRowOut.model_validate(item, from_attributes=True) for item in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )
