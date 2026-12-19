"""Campaign mutes (database-design §3.14). A mute is active while `starts_at <= t < ends_at`."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True, slots=True)
class MuteRow:
    id: uuid.UUID
    campaign_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None


def create(
    session: Session,
    campaign_id: uuid.UUID,
    *,
    user_id: uuid.UUID,
    days: int,
    reason: str | None,
) -> MuteRow:
    """Start a mute now. Both ends come from the database clock, which also decides when it ends,
    so a mute can never end before it started whatever the application server's clock says."""
    row = session.execute(
        text(
            "INSERT INTO campaign_mutes (campaign_id, muted_by, starts_at, ends_at, reason) "
            "VALUES (:c, :u, now(), now() + make_interval(days => :days), :r) "
            "RETURNING id, campaign_id, starts_at, ends_at, reason"
        ),
        {"c": campaign_id, "u": user_id, "days": days, "r": reason},
    ).one()
    return MuteRow(*row)


def end(session: Session, campaign_id: uuid.UUID, mute_id: uuid.UUID) -> bool:
    """End a mute now (`ends_at = now()`). False when no such mute belongs to the campaign."""
    result = session.execute(
        text(
            "UPDATE campaign_mutes "
            "SET ends_at = GREATEST(now(), starts_at + interval '1 microsecond') "
            "WHERE id = :id AND campaign_id = :c AND ends_at > now()"
        ),
        {"id": mute_id, "c": campaign_id},
    )
    if getattr(result, "rowcount", 0):
        return True
    # Already ended mutes are fine (DELETE is idempotent); unknown ones are not.
    return bool(
        session.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM campaign_mutes WHERE id = :id AND campaign_id = :c)"
            ),
            {"id": mute_id, "c": campaign_id},
        ).scalar()
    )


def active_mute(session: Session, campaign_id: uuid.UUID, at: datetime) -> MuteRow | None:
    row = session.execute(
        text(
            "SELECT id, campaign_id, starts_at, ends_at, reason FROM campaign_mutes "
            "WHERE campaign_id = :c AND starts_at <= :at AND ends_at > :at "
            "ORDER BY ends_at DESC LIMIT 1"
        ),
        {"c": campaign_id, "at": at},
    ).first()
    return MuteRow(*row) if row else None


def active_by_campaign(
    session: Session, campaign_ids: Sequence[uuid.UUID], at: datetime
) -> dict[uuid.UUID, MuteRow]:
    """The active mute of each campaign that has one (the one that ends last)."""
    if not campaign_ids:
        return {}
    rows = session.execute(
        text(
            "SELECT DISTINCT ON (campaign_id) id, campaign_id, starts_at, ends_at, reason "
            "FROM campaign_mutes "
            "WHERE campaign_id = ANY(:ids) AND starts_at <= :at AND ends_at > :at "
            "ORDER BY campaign_id, ends_at DESC"
        ),
        {"ids": list(campaign_ids), "at": at},
    ).all()
    return {row[1]: MuteRow(*row) for row in rows}
