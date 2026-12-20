"""The stale-data rule behind `GET /status` and the banner (FR-20)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from anometrics.core.clock import Clock
from anometrics.core.formatting import format_date
from anometrics.repositories import jobs as jobs_repo

STALE_AFTER = timedelta(hours=26)


@dataclass(frozen=True, slots=True)
class LatestRunView:
    id: str
    status: str
    error_code: str | None


@dataclass(frozen=True, slots=True)
class StatusView:
    data_stale: bool
    reason: str | None
    message: str | None
    last_success_at: datetime | None
    latest_run: LatestRunView | None


def get_status(session: Session, *, clock: Clock, display_time_zone: str) -> StatusView:
    """Stale when the latest top-level run failed (or was partial), or nothing succeeded in 26 h."""
    now = clock.now()
    latest = jobs_repo.latest_parent_run(session)
    last_success = jobs_repo.last_success_at(session)
    latest_view = (
        None if latest is None else LatestRunView(str(latest.id), latest.status, latest.error_code)
    )

    if latest is not None and latest.status in ("failed", "partial"):
        when = (latest.finished_at or latest.started_at).astimezone(ZoneInfo(display_time_zone))
        message = (
            "Data may be out of date: last update failed at "
            f"{when:%H:%M} on {format_date(when.date())}."
        )
        return StatusView(True, "last_run_failed", message, last_success, latest_view)
    if last_success is None or now - last_success > STALE_AFTER:
        return StatusView(
            True,
            "no_recent_success",
            "No data update in the last 26 hours.",
            last_success,
            latest_view,
        )
    return StatusView(False, None, None, last_success, latest_view)
