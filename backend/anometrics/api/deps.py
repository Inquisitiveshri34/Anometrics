"""Request dependencies: database session, clock and the (temporary) account scope."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from anometrics.core.clock import Clock, SystemClock
from anometrics.core.config import Settings
from anometrics.db.session import get_session_factory
from anometrics.services import dashboard


def get_session() -> Iterator[Session]:
    """One session per request; every endpoint in this PR only reads."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def get_clock() -> Clock:
    return SystemClock()


def ensure_scope_is_safe(settings: Settings) -> None:
    """The temporary scope exposes every account, so it must never run in the cloud."""
    if settings.anometrics_env == "cloud":
        raise RuntimeError(
            "The temporary all-accounts scope cannot run with ANOMETRICS_ENV=cloud; "
            "authentication arrives in PR-17."
        )


def get_scope(session: Annotated[Session, Depends(get_session)]) -> list[uuid.UUID]:
    # TODO(PR-17): replace with the accounts linked to the authenticated user.
    return dashboard.all_account_ids(session)


SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[Clock, Depends(get_clock)]
ScopeDep = Annotated[list[uuid.UUID], Depends(get_scope)]
