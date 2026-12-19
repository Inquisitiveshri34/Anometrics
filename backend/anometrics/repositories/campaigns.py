"""Campaigns: metadata sync and first-activity bookkeeping."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.sources.base import CampaignInfo


def upsert_campaigns(
    session: Session, account_id: uuid.UUID, campaigns: Iterable[CampaignInfo], changed_on: date
) -> dict[str, uuid.UUID]:
    """Upsert by `(account_id, external_id)`; return external id -> campaign id.

    A status change on an existing campaign records `status_changed_on = changed_on`.
    """
    ids: dict[str, uuid.UUID] = {}
    for info in campaigns:
        campaign_id = session.execute(
            text(
                "INSERT INTO campaigns AS c (account_id, external_id, name, status, channel_type) "
                "VALUES (:account_id, :external_id, :name, :status, :channel_type) "
                "ON CONFLICT (account_id, external_id) DO UPDATE SET "
                "  name = EXCLUDED.name, "
                "  channel_type = COALESCE(EXCLUDED.channel_type, c.channel_type), "
                "  status_changed_on = CASE WHEN c.status IS DISTINCT FROM EXCLUDED.status "
                "    THEN :changed_on ELSE c.status_changed_on END, "
                "  status = EXCLUDED.status, "
                "  updated_at = CASE WHEN (c.name, c.status) IS DISTINCT FROM "
                "    (EXCLUDED.name, EXCLUDED.status) THEN now() ELSE c.updated_at END "
                "RETURNING id"
            ),
            {
                "account_id": account_id,
                "external_id": info.external_id,
                "name": info.name,
                "status": info.status,
                "channel_type": info.channel_type,
                "changed_on": changed_on,
            },
        ).scalar_one()
        ids[info.external_id] = campaign_id
    return ids


def get_campaign_ids(session: Session, account_id: uuid.UUID) -> dict[str, uuid.UUID]:
    rows = session.execute(
        text("SELECT external_id, id FROM campaigns WHERE account_id = :a"), {"a": account_id}
    ).all()
    return {external_id: campaign_id for external_id, campaign_id in rows}


def update_first_active_dates(session: Session, account_id: uuid.UUID) -> None:
    """`first_active_date` = earliest date with any non-zero metric among non-filled rows."""
    session.execute(
        text(
            "UPDATE campaigns c SET first_active_date = f.first_day "
            "FROM (SELECT d.campaign_id, min(d.metric_date) AS first_day "
            "      FROM daily_metrics d JOIN campaigns k ON k.id = d.campaign_id "
            "      WHERE k.account_id = :a AND NOT d.is_filled "
            "        AND (d.impressions > 0 OR d.clicks > 0 OR d.cost_micros > 0 "
            "             OR d.conversions > 0 OR d.conversion_value_micros > 0) "
            "      GROUP BY d.campaign_id) f "
            "WHERE c.id = f.campaign_id AND c.first_active_date IS DISTINCT FROM f.first_day"
        ),
        {"a": account_id},
    )
