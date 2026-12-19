"""In-app notifications (database-design §3.13). The unique key makes every call idempotent."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session


def create_in_app(session: Session, alert_ids: list[uuid.UUID], sent_at: datetime) -> int:
    """One `sent` in-app notification per user linked to each alert's account.

    Accounts that switched in-app notifications off are skipped. Returns how many rows were new;
    an alert that was already notified at the same severity creates none.
    """
    if not alert_ids:
        return 0
    result = session.execute(
        text(
            "INSERT INTO notifications (alert_id, user_id, channel, recipient, alert_severity, "
            "  status, attempts, sent_at) "
            "SELECT a.id, ua.user_id, 'in_app', CAST(ua.user_id AS text), a.severity, 'sent', "
            "  0, :sent_at "
            "FROM alerts a "
            "JOIN user_accounts ua ON ua.account_id = a.account_id "
            "LEFT JOIN detection_settings s ON s.account_id = a.account_id "
            "WHERE a.id = ANY(:ids) AND COALESCE(s.in_app_enabled, true) "
            "ON CONFLICT (alert_id, channel, recipient, alert_severity) DO NOTHING"
        ),
        {"ids": alert_ids, "sent_at": sent_at},
    )
    return int(getattr(result, "rowcount", 0) or 0)
