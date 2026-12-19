"""Enums, dataclasses and constants for detection (pure, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Metric(StrEnum):
    COST = "cost"
    CLICKS = "clicks"
    IMPRESSIONS = "impressions"
    CTR = "ctr"
    CPC = "cpc"
    CONVERSIONS = "conversions"
    CVR = "cvr"
    CPA = "cpa"


class Direction(StrEnum):
    SPIKE = "spike"
    DROP = "drop"


class Method(StrEnum):
    ZSCORE = "zscore"
    MAD = "mad"


class SkipReason(StrEnum):
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    LOW_VOLUME = "LOW_VOLUME"
    UNDEFINED = "UNDEFINED"
    INACTIVE = "INACTIVE"


@dataclass(frozen=True, slots=True)
class DayRow:
    day: date
    impressions: float
    clicks: float
    cost: float  # currency units
    conversions: float
    is_filled: bool = False


@dataclass(frozen=True, slots=True)
class DetectionSettings:
    method: Method = Method.ZSCORE
    window_days: int = 14
    threshold: float = 3.0
    min_history_days: int = 7
    conversion_lag_days: int = 2
    min_impressions_ctr: float = 500
    min_clicks_cpc: float = 20
    min_clicks_cvr: float = 30
    min_conversions: float = 2
    min_cost: float = 1.0
    zero_conv_min_baseline: float = 3.0
    zero_conv_min_click_share: float = 0.5


@dataclass(frozen=True, slots=True)
class CampaignActivity:
    first_active_date: date | None
    inactive_from: date | None = None  # campaign not active on/after this day

    def active_on(self, day: date) -> bool:
        return (
            self.first_active_date is not None
            and day >= self.first_active_date
            and (self.inactive_from is None or day < self.inactive_from)
        )


MAX_EXCLUDED = 3
RELATIVE_FLOOR = 0.05
MAD_SCALE = 1.4826
ABSOLUTE_FLOORS: dict[Metric, float] = {
    Metric.COST: 1.0,
    Metric.CLICKS: 1.0,
    Metric.IMPRESSIONS: 10.0,
    Metric.CONVERSIONS: 0.5,
    Metric.CTR: 0.001,
    Metric.CVR: 0.002,
    Metric.CPC: 0.0,
    Metric.CPA: 0.0,
}
