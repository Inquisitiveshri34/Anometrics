"""Baseline window selection (detection-method §4.1)."""

from __future__ import annotations

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from datetime import date, timedelta

from anometrics.detect.metrics import value
from anometrics.detect.types import (
    MAX_EXCLUDED,
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Metric,
    SkipReason,
)


def select_baseline(
    series: Sequence[DayRow],
    metric: Metric,
    target: date,
    flagged: AbstractSet[tuple[Metric, date]],
    settings: DetectionSettings,
    activity: CampaignActivity,
) -> list[DayRow] | SkipReason:
    """Pick up to W clean days before ``target``, oldest first.

    Raises ValueError if ``series`` contains the same day twice.
    """
    days = [row.day for row in series]
    if len(set(days)) != len(days):
        raise ValueError("series contains duplicate days")

    window_days = settings.window_days
    earliest = target - timedelta(days=2 * window_days)
    candidates = sorted(
        (
            row
            for row in series
            if earliest <= row.day < target
            and activity.active_on(row.day)
            and value(row, metric) is not None
        ),
        key=lambda row: row.day,
        reverse=True,
    )

    excluded = 0
    window: list[DayRow] = []
    for row in candidates:
        if (metric, row.day) in flagged and excluded < MAX_EXCLUDED:
            excluded += 1
            continue
        window.append(row)
        if len(window) == window_days:
            break

    if len(window) < settings.min_history_days:
        return SkipReason.INSUFFICIENT_HISTORY
    window.reverse()
    return window
