"""Time-zone aware date helpers. `metric_date` is a date in the account's own time zone."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def validate_tz(name: str) -> None:
    """Raise `ValueError` when `name` is not a known IANA time zone."""
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError(f"unknown time zone: {name!r}") from exc


def local_today(tz_name: str, now_utc: datetime) -> date:
    """The calendar date in `tz_name` at the (timezone-aware) instant `now_utc`."""
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    validate_tz(tz_name)
    return now_utc.astimezone(ZoneInfo(tz_name)).date()


def local_yesterday(tz_name: str, now_utc: datetime) -> date:
    return local_today(tz_name, now_utc) - timedelta(days=1)


def date_range(start: date, end: date) -> list[date]:
    """Every date from `start` to `end`, both inclusive; empty when `end < start`."""
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def simulated_run_time(run_date: date, tz_name: str) -> datetime:
    """06:30 on `run_date` in `tz_name` (the scheduled run time), as a UTC instant.

    Replays with `--as-of D` stamp what they record with this time instead of the wall clock.
    """
    validate_tz(tz_name)
    local = datetime.combine(run_date, time(6, 30), tzinfo=ZoneInfo(tz_name))
    return local.astimezone(UTC)
