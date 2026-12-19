"""Per-account detection settings, read as the pure `detect.DetectionSettings`."""

from __future__ import annotations

import uuid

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
