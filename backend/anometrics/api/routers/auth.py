"""Login, silent refresh and logout. The refresh token lives in an HttpOnly cookie."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from anometrics.api.deps import ClockDep, SessionDep, SettingsDep, require_csrf_header
from anometrics.api.schemas.auth import LoginRequest, LoginResponse, UserOut
from anometrics.core.config import Settings
from anometrics.services import auth as auth_service
from anometrics.services.auth import AuthResult

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "am_refresh"
COOKIE_PATH = "/api/v1/auth"


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.refresh_token_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )


def _body(result: AuthResult) -> LoginResponse:
    return LoginResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
        user=UserOut(id=result.user.id, email=result.user.email, is_admin=result.user.is_admin),
    )


@router.post("/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> LoginResponse:
    result = auth_service.login(session, settings, clock, body.email, body.password)
    _set_cookie(response, settings, result.refresh_token)
    return _body(result)


@router.post("/refresh", response_model=LoginResponse, dependencies=[Depends(require_csrf_header)])
def refresh(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    am_refresh: Annotated[str | None, Cookie()] = None,
) -> LoginResponse:
    result = auth_service.refresh(session, settings, clock, am_refresh)
    _set_cookie(response, settings, result.refresh_token)
    return _body(result)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf_header)],
)
def logout(
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    am_refresh: Annotated[str | None, Cookie()] = None,
) -> Response:
    auth_service.logout(session, clock, am_refresh)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )
    return response
