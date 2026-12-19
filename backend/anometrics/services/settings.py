"""Read and change an account's detection and alert settings (FR-16)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from anometrics.core.clock import Clock
from anometrics.repositories import metrics as metrics_repo
from anometrics.repositories import settings as settings_repo
from anometrics.services.dashboard import NotFoundError


def _require_account(
    session: Session, scope: Sequence[uuid.UUID], account_id: uuid.UUID
) -> uuid.UUID:
    if metrics_repo.get_account(session, scope, account_id) is None:
        raise NotFoundError("account")
    return account_id


def _to_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "method": row["method"],
        "window_days": row["window_days"],
        "threshold": float(row["threshold"]),
        "min_history_days": row["min_history_days"],
        "lookback_days": row["lookback_days"],
        "conversion_lag_days": row["conversion_lag_days"],
        "min_volume": {
            "impressions_for_ctr": row["min_impressions_ctr"],
            "clicks_for_cpc": row["min_clicks_cpc"],
            "clicks_for_cvr": row["min_clicks_cvr"],
            "conversions": row["min_conversions"],
            "cost": row["min_cost_micros"] / 1_000_000,
        },
        "zero_conversion": {
            "min_baseline": row["zero_conv_min_baseline"],
            "min_click_share": row["zero_conv_min_click_share"],
        },
        "channels": {
            "in_app": row["in_app_enabled"],
            "email": row["email_enabled"],
            "email_min_severity": row["email_min_severity"],
            "email_recipients": list(row["email_recipients"]),
        },
        "updated_at": row["updated_at"],
    }


def get_settings(
    session: Session, scope: Sequence[uuid.UUID], account_id: uuid.UUID
) -> dict[str, Any]:
    _require_account(session, scope, account_id)
    view = _to_view(settings_repo.get_editable(session, account_id))
    session.commit()  # get_editable creates a missing default row
    return view


def update_settings(
    session: Session,
    scope: Sequence[uuid.UUID],
    account_id: uuid.UUID,
    values: dict[str, Any],
    *,
    user_id: uuid.UUID,
    clock: Clock,
) -> dict[str, Any]:
    _require_account(session, scope, account_id)
    now: datetime = clock.now()
    settings_repo.update_editable(session, account_id, values, user_id=user_id, at=now)
    view = _to_view(settings_repo.get_editable(session, account_id))
    session.commit()
    return view


def list_history(
    session: Session,
    scope: Sequence[uuid.UUID],
    account_id: uuid.UUID,
    *,
    page: int,
    page_size: int,
) -> tuple[list[settings_repo.HistoryRow], int]:
    _require_account(session, scope, account_id)
    return settings_repo.list_history(
        session, account_id, limit=page_size, offset=(page - 1) * page_size
    )
