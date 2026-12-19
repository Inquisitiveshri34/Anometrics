"""Pure detection core: metric values, baseline selection and scoring."""

from anometrics.detect.baseline import select_baseline
from anometrics.detect.metrics import value
from anometrics.detect.scoring import Score, centre_and_spread, score_value, spread_floor
from anometrics.detect.types import (
    ABSOLUTE_FLOORS,
    MAD_SCALE,
    MAX_EXCLUDED,
    RELATIVE_FLOOR,
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Direction,
    Method,
    Metric,
    SkipReason,
)

__all__ = [
    "ABSOLUTE_FLOORS",
    "MAD_SCALE",
    "MAX_EXCLUDED",
    "RELATIVE_FLOOR",
    "CampaignActivity",
    "DayRow",
    "DetectionSettings",
    "Direction",
    "Method",
    "Metric",
    "Score",
    "SkipReason",
    "centre_and_spread",
    "score_value",
    "select_baseline",
    "spread_floor",
    "value",
]
