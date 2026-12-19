"""The signed-in user and their linked accounts."""

from __future__ import annotations

from fastapi import APIRouter

from anometrics.api.deps import CurrentUserDep, SessionDep
from anometrics.api.schemas.auth import AccountRef, MeResponse
from anometrics.services import auth as auth_service

router = APIRouter(tags=["auth"])


@router.get("/me", response_model=MeResponse)
def get_me(user: CurrentUserDep, session: SessionDep) -> MeResponse:
    view = auth_service.me(session, user)
    return MeResponse(
        id=view.user.id,
        email=view.user.email,
        is_admin=view.user.is_admin,
        accounts=[AccountRef(id=a.id, name=a.name) for a in view.accounts],
    )
