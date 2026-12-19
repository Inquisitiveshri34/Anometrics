"""Per-account detection settings, read as the pure `detect.DetectionSettings`."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from anometrics.detect.types import DetectionSettings, Method


def get_detection_settings(session: Session, account_id: uuid.UUID) -> DetectionSettings:
    """The account's settings; the documented defaults when it has no row yet."""
    row = (
        session.execute(
            text(
                "SELECT method, window_days, threshold, min_history_days, conversion_lag_days, "
                "  min_impressions_ctr, min_clicks_cpc, min_clicks_cvr, min_conversions, "
                "  min_cost_micros, zero_conv_min_baseline, zero_conv_min_click_share "
                "FROM detection_settings WHERE account_id = :a"
            ),
            {"a": account_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return DetectionSettings()
    return DetectionSettings(
        method=Method(row["method"]),
        window_days=int(row["window_days"]),
        threshold=float(row["threshold"]),
        min_history_days=int(row["min_history_days"]),
        conversion_lag_days=int(row["conversion_lag_days"]),
        min_impressions_ctr=float(row["min_impressions_ctr"]),
        min_clicks_cpc=float(row["min_clicks_cpc"]),
        min_clicks_cvr=float(row["min_clicks_cvr"]),
        min_conversions=float(row["min_conversions"]),
        min_cost=float(row["min_cost_micros"]) / 1_000_000,
        zero_conv_min_baseline=float(row["zero_conv_min_baseline"]),
        zero_conv_min_click_share=float(row["zero_conv_min_click_share"]),
    )


# -- the editable settings (FR-16) ---------------------------------------------------------------

# Column name -> how a stored value is compared and logged (history `field` = column name).
EDITABLE_COLUMNS: tuple[str, ...] = (
    "method",
    "window_days",
    "threshold",
    "min_history_days",
    "lookback_days",
    "conversion_lag_days",
    "min_impressions_ctr",
    "min_clicks_cpc",
    "min_clicks_cvr",
    "min_conversions",
    "min_cost_micros",
    "zero_conv_min_baseline",
    "zero_conv_min_click_share",
    "in_app_enabled",
    "email_enabled",
    "email_min_severity",
    "email_recipients",
)


def _plain(value: Any) -> Any:
    """A JSON-friendly value: numerics become int when whole, else float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list | tuple):
        return list(value)
    return value


def get_editable(session: Session, account_id: uuid.UUID) -> dict[str, Any]:
    """Current values by column name plus `updated_at`; the row is created if missing."""
    session.execute(
        text("INSERT INTO detection_settings (account_id) VALUES (:a) ON CONFLICT DO NOTHING"),
        {"a": account_id},
    )
    row = (
        session.execute(
            text(
                "SELECT " + ", ".join(EDITABLE_COLUMNS) + ", updated_at "
                "FROM detection_settings WHERE account_id = :a"
            ),
            {"a": account_id},
        )
        .mappings()
        .one()
    )
    return {key: _plain(value) for key, value in row.items()}


def update_editable(
    session: Session,
    account_id: uuid.UUID,
    values: dict[str, Any],
    *,
    user_id: uuid.UUID,
    at: datetime,
) -> list[str]:
    """Write the changed columns and one history row per change. Returns the changed fields."""
    current = get_editable(session, account_id)
    changed = [col for col in EDITABLE_COLUMNS if _plain(values[col]) != current[col]]
    if not changed:
        return []
    assignments = ", ".join(f"{col} = :{col}" for col in changed)
    session.execute(
        text(
            f"UPDATE detection_settings SET {assignments}, updated_by = :user, "  # noqa: S608
            "updated_at = :at WHERE account_id = :a"
        ),
        {**{col: values[col] for col in changed}, "user": user_id, "at": at, "a": account_id},
    )
    for col in changed:
        session.execute(
            text(
                "INSERT INTO settings_history (account_id, field, old_value, new_value, "
                "changed_by, changed_at) VALUES (:a, :f, CAST(:old AS jsonb), "
                "CAST(:new AS jsonb), :user, :at)"
            ),
            {
                "a": account_id,
                "f": col,
                "old": json.dumps(current[col]),
                "new": json.dumps(_plain(values[col])),
                "user": user_id,
                "at": at,
            },
        )
    return changed


@dataclass(frozen=True, slots=True)
class HistoryRow:
    field: str
    old_value: Any
    new_value: Any
    changed_by: str | None
    changed_at: datetime


def list_history(
    session: Session, account_id: uuid.UUID, *, limit: int, offset: int
) -> tuple[list[HistoryRow], int]:
    total = session.execute(
        text("SELECT count(*) FROM settings_history WHERE account_id = :a"), {"a": account_id}
    ).scalar_one()
    rows = session.execute(
        text(
            "SELECT h.field, h.old_value, h.new_value, u.email, h.changed_at "
            "FROM settings_history h LEFT JOIN users u ON u.id = h.changed_by "
            "WHERE h.account_id = :a ORDER BY h.changed_at DESC, h.id DESC "
            "LIMIT :limit OFFSET :offset"
        ),
        {"a": account_id, "limit": limit, "offset": offset},
    ).all()
    return [HistoryRow(*row) for row in rows], int(total)
