"""Request dependencies: database session, clock, settings, the signed-in user and their scope."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, Header
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.config import Settings, get_settings
from anometrics.core.security import decode_access_token
from anometrics.db.session import get_engine, get_session_factory
from anometrics.jobs.runner import JobRunner, LocalRunner
from anometrics.jobs.runner_cloud import CloudRunJobRunner
from anometrics.services import auth as auth_service
from anometrics.services.auth import (
    CsrfCheckFailedError,
    ForbiddenError,
    UnauthenticatedError,
    UserRecord,
)


def get_session() -> Iterator[Session]:
    """One session per request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def get_clock() -> Clock:
    return SystemClock()


def get_app_settings() -> Settings:
    return get_settings()


SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[Clock, Depends(get_clock)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_current_user(
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
) -> UserRecord:
    """401 `UNAUTHENTICATED` (missing, malformed or tampered token) or `TOKEN_EXPIRED`."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthenticatedError("Please sign in.")
    claims = decode_access_token(token.strip())  # TokenExpired / TokenInvalid map to 401
    return auth_service.get_active_user(session, claims.user_id)


CurrentUserDep = Annotated[UserRecord, Depends(get_current_user)]


def get_scope(user: CurrentUserDep, session: SessionDep) -> list[uuid.UUID]:
    """Account IDs linked to the user, read on every request so new links apply at once."""
    return auth_service.scope_for(session, user.id)


def require_admin(user: CurrentUserDep) -> UserRecord:
    if not user.is_admin:
        raise ForbiddenError("Only administrators can do that.")
    return user


def require_csrf_header(
    x_requested_with: Annotated[str | None, Header()] = None,
) -> None:
    """Refresh and logout only act on a request carrying this header (blocks cross-site posts)."""
    if x_requested_with != "anometrics":
        raise CsrfCheckFailedError("The request could not be verified.")


ScopeDep = Annotated[list[uuid.UUID], Depends(get_scope)]
AdminDep = Annotated[UserRecord, Depends(require_admin)]


def get_engine_dep() -> Engine:
    return get_engine()


def get_job_runner(
    background_tasks: BackgroundTasks, engine: Annotated[Engine, Depends(get_engine_dep)]
) -> JobRunner:
    """Where admin-triggered jobs run: a Cloud Run job in the cloud, this process otherwise."""
    settings = get_settings()
    if settings.anometrics_env == "cloud":
        return CloudRunJobRunner(settings)
    return LocalRunner(background_tasks, engine)


EngineDep = Annotated[Engine, Depends(get_engine_dep)]
JobRunnerDep = Annotated[JobRunner, Depends(get_job_runner)]
