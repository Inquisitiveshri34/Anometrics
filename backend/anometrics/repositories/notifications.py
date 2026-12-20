"""In-app notifications (database-design §3.13). The unique key makes every call idempotent."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


def create_in_app(session: Session, alert_ids: list[uuid.UUID], sent_at: datetime) -> int:
    """One in-app notification per user linked to each alert's account.

    A campaign that is muted at `sent_at` gets `skipped_muted` rows instead of `sent` ones: the
    alert is stored and visible, but nobody is told. Accounts that switched in-app notifications
    off are skipped. Returns how many `sent` rows were new; an alert that was already notified at
    the same severity creates none.
    """
    if not alert_ids:
        return 0
    muted_now = (
        "EXISTS (SELECT 1 FROM campaign_mutes m WHERE m.campaign_id = a.campaign_id "
        "AND m.starts_at <= :sent_at AND m.ends_at > :sent_at)"
    )
    # Alerts that are muted at notification time are flagged, once, with a `muted` event.
    session.execute(
        text(
            "WITH flagged AS ("
            "  UPDATE alerts a SET is_muted = true, updated_at = :sent_at "
            "  WHERE a.id = ANY(:ids) AND NOT a.is_muted AND " + muted_now + " RETURNING a.id) "
            "INSERT INTO alert_events (alert_id, event_type) SELECT id, 'muted' FROM flagged"
        ),
        {"ids": alert_ids, "sent_at": sent_at},
    )
    result = session.execute(
        text(
            "INSERT INTO notifications (alert_id, user_id, channel, recipient, alert_severity, "
            "  status, attempts, sent_at) "
            "SELECT a.id, ua.user_id, 'in_app', CAST(ua.user_id AS text), a.severity, "
            "  CASE WHEN " + muted_now + " THEN 'skipped_muted' ELSE 'sent' END, 0, "
            "  CASE WHEN " + muted_now + " THEN NULL ELSE CAST(:sent_at AS timestamptz) END "
            "FROM alerts a "
            "JOIN user_accounts ua ON ua.account_id = a.account_id "
            "LEFT JOIN detection_settings s ON s.account_id = a.account_id "
            "WHERE a.id = ANY(:ids) AND COALESCE(s.in_app_enabled, true) "
            "ON CONFLICT (alert_id, channel, recipient, alert_severity) DO NOTHING "
            "RETURNING status"
        ),
        {"ids": alert_ids, "sent_at": sent_at},
    )
    return sum(1 for row in result if row[0] == "sent")


@dataclass(frozen=True, slots=True)
class InAppRow:
    id: uuid.UUID
    alert_id: uuid.UUID
    severity: str
    campaign_name: str
    headline: str
    created_at: datetime
    read_at: datetime | None


# Only delivered ("sent") in-app rows of alerts in the caller's accounts count as notifications.
_VISIBLE = (
    "FROM notifications n JOIN alerts a ON a.id = n.alert_id "
    "JOIN campaigns c ON c.id = a.campaign_id "
    "WHERE n.user_id = :user AND n.channel = 'in_app' AND n.status = 'sent' "
    "AND a.account_id = ANY(:scope) "
)


def list_in_app(
    session: Session,
    user_id: uuid.UUID,
    scope: Sequence[uuid.UUID],
    *,
    unread: bool,
    limit: int,
    offset: int,
) -> tuple[list[InAppRow], int]:
    where = _VISIBLE + ("AND n.read_at IS NULL " if unread else "")
    params = {"user": user_id, "scope": list(scope)}
    total = session.execute(text("SELECT count(*) " + where), params).scalar_one()
    rows = session.execute(
        text(
            "SELECT n.id, n.alert_id, n.alert_severity, c.name, a.headline, n.created_at, "
            "  n.read_at " + where + "ORDER BY n.created_at DESC, n.id LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).all()
    return [InAppRow(*row) for row in rows], int(total)


def unread_count(session: Session, user_id: uuid.UUID, scope: Sequence[uuid.UUID]) -> int:
    return int(
        session.execute(
            text("SELECT count(*) " + _VISIBLE + "AND n.read_at IS NULL"),
            {"user": user_id, "scope": list(scope)},
        ).scalar_one()
    )


def mark_read(
    session: Session,
    user_id: uuid.UUID,
    scope: Sequence[uuid.UUID],
    notification_id: uuid.UUID,
    at: datetime,
) -> bool:
    """Mark one of the user's notifications read. False when it is not theirs (or unknown)."""
    row = session.execute(
        text(
            "UPDATE notifications n SET read_at = COALESCE(n.read_at, :at) FROM alerts a "
            "WHERE n.id = :id AND n.user_id = :user AND n.channel = 'in_app' "
            "AND a.id = n.alert_id AND a.account_id = ANY(:scope) RETURNING n.id"
        ),
        {"id": notification_id, "user": user_id, "scope": list(scope), "at": at},
    ).first()
    return row is not None


# -- email (FR-10) -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EmailTarget:
    """An alert that should be emailed, with who gets it."""

    alert_id: uuid.UUID
    account_id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_name: str
    metric_date: date
    severity: str
    recipients: list[str]
    is_update: bool  # an email for a lower severity of this alert already went out
    is_muted: bool


_SEVERITY_ORDER = "CASE {col} WHEN 'critical' THEN 2 WHEN 'warning' THEN 1 ELSE 0 END"


def load_email_targets(
    session: Session, alert_ids: Sequence[uuid.UUID], at: datetime
) -> list[EmailTarget]:
    """Alerts whose account has email on, recipients, and a minimum severity they reach.

    Retracted alerts send no email.
    """
    if not alert_ids:
        return []
    rows = session.execute(
        text(
            "SELECT a.id, a.account_id, a.campaign_id, c.name, a.metric_date, a.severity, "
            "  s.email_recipients, "
            "  EXISTS (SELECT 1 FROM notifications p WHERE p.alert_id = a.id "
            "    AND p.channel = 'email' AND p.status IN ('sent', 'failed') "
            "    AND p.alert_severity <> a.severity), "
            "  EXISTS (SELECT 1 FROM campaign_mutes m WHERE m.campaign_id = a.campaign_id "
            "    AND m.starts_at <= :at AND m.ends_at > :at) "
            "FROM alerts a JOIN campaigns c ON c.id = a.campaign_id "
            "JOIN detection_settings s ON s.account_id = a.account_id "
            "WHERE a.id = ANY(:ids) AND a.status <> 'retracted' AND s.email_enabled "
            "AND cardinality(s.email_recipients) > 0 "
            "AND "
            + _SEVERITY_ORDER.format(col="a.severity")
            + " >= "
            + _SEVERITY_ORDER.format(col="s.email_min_severity")
            + " "
            "ORDER BY a.metric_date, a.created_at, a.id"
        ),
        {"ids": list(alert_ids), "at": at},
    ).all()
    return [
        EmailTarget(
            alert_id=r[0],
            account_id=r[1],
            campaign_id=r[2],
            campaign_name=r[3],
            metric_date=r[4],
            severity=r[5],
            recipients=list(dict.fromkeys(addr.strip() for addr in r[6] if addr.strip())),
            is_update=bool(r[7]),
            is_muted=bool(r[8]),
        )
        for r in rows
    ]


def claim_email(
    session: Session, alert_id: uuid.UUID, recipient: str, severity: str, *, status: str
) -> uuid.UUID | None:
    """Reserve the one email row for `(alert, recipient, severity)`; None when it exists already.

    The unique key is what stops a second send, however often the pipeline runs.
    """
    return session.execute(
        text(
            "INSERT INTO notifications (alert_id, user_id, channel, recipient, alert_severity, "
            "  status, attempts) VALUES (:a, NULL, 'email', :r, :s, :status, 0) "
            "ON CONFLICT (alert_id, channel, recipient, alert_severity) DO NOTHING RETURNING id"
        ),
        {"a": alert_id, "r": recipient, "s": severity, "status": status},
    ).scalar()


def finish_email(
    session: Session,
    notification_id: uuid.UUID,
    *,
    sent: bool,
    attempts: int,
    error: str | None,
    at: datetime,
) -> None:
    session.execute(
        text(
            "UPDATE notifications SET status = :status, attempts = :attempts, "
            "  last_error = :error, sent_at = :sent_at WHERE id = :id"
        ),
        {
            "id": notification_id,
            "status": "sent" if sent else "failed",
            "attempts": attempts,
            "error": error,
            "sent_at": at if sent else None,
        },
    )
