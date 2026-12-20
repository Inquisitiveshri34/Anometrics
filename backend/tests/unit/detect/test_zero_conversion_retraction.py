"""A zero-conversion anomaly must survive the lagged ordinary conversions z-score pass."""

from __future__ import annotations

from datetime import date, timedelta

from anometrics.detect.engine import score_campaign, targets_for
from anometrics.detect.types import (
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Metric,
)

START = date(2026, 1, 1)
ACTIVE = CampaignActivity(first_active_date=START)
SETTINGS = DetectionSettings()
# Noisy conversions (weekday highs, weekend lows) so that a zero is *not* 3 spreads away.
CONVERSIONS = (22.0, 4.0, 25.0, 3.0, 21.0, 5.0, 24.0)


def _series(zero_day: date, days: int = 45) -> list[DayRow]:
    rows = []
    for i in range(days):
        day = START + timedelta(days=i)
        rows.append(
            DayRow(
                day=day,
                impressions=10_000.0,
                clicks=400.0,
                cost=3_800.0,
                conversions=0.0 if day == zero_day else CONVERSIONS[i % 7],
            )
        )
    return rows


def test_zero_conversion_anomaly_is_not_retracted_by_the_lagged_zscore_pass() -> None:
    zero_day = START + timedelta(days=36)
    series = _series(zero_day)
    # Two days later (the conversion lag) the ordinary pass scores `zero_day` again.
    run_date = zero_day + timedelta(days=1 + SETTINGS.conversion_lag_days)
    result = score_campaign(
        series,
        targets=targets_for(run_date, SETTINGS),
        flagged={(Metric.CONVERSIONS, zero_day)},  # raised by the zero-conversion rule earlier
        settings=SETTINGS,
        activity=ACTIVE,
    )
    assert (Metric.CONVERSIONS, zero_day) not in result.retractions


def test_ordinary_conversion_anomaly_that_recovers_is_still_retracted() -> None:
    day = START + timedelta(days=36)
    series = _series(zero_date := START + timedelta(days=200))  # no zero anywhere
    assert zero_date not in {r.day for r in series}
    run_date = day + timedelta(days=1 + SETTINGS.conversion_lag_days)
    result = score_campaign(
        series,
        targets=targets_for(run_date, SETTINGS),
        flagged={(Metric.CONVERSIONS, day)},  # flagged earlier, data has since normalised
        settings=SETTINGS,
        activity=ACTIVE,
    )
    assert (Metric.CONVERSIONS, day) in result.retractions
