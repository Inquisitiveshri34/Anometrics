"""Liveness (`/health`) and readiness (`/ready`) endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from anometrics.api.deps import EngineDep
from anometrics.core.errors import AnometricsError
from anometrics.core.logging import get_logger

router = APIRouter(tags=["health"])
_log = get_logger(__name__)


@router.get("/health")
def health() -> dict[str, str]:
    """The process is up. Never touches the database."""
    return {"status": "ok"}


@router.get("/ready")
def ready(engine: EngineDep) -> dict[str, str]:
    """The process can serve traffic: the database answers `SELECT 1`."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        _log.warning("not_ready", error=type(exc).__name__)
        raise AnometricsError("The database is not reachable.", "NOT_READY") from exc
    return {"status": "ready"}
