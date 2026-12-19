"""Pure detection core: metric values, baseline selection and scoring."""

from anometrics.detect.baseline import select_baseline
from anometrics.detect.engine import score_campaign, targets_for
from anometrics.detect.metrics import value
from anometrics.detect.rules import passes_min_volume
from anometrics.detect.scoring import Score, centre_and_spread, score_value, spread_floor
from anometrics.detect.severity import is_bad, severity_for
from anometrics.detect.types import (
    ABSOLUTE_FLOORS,
    CONVERSION_METRICS,
    CRITICAL_DROP_RATIO,
    CRITICAL_SPIKE_RATIO,
    CRITICAL_Z,
    MAD_SCALE,
    MAX_EXCLUDED,
    RATIO_CRITICAL_METRICS,
    RELATIVE_FLOOR,
    VOLUME_METRICS,
    Anomaly,
    CampaignActivity,
    DayRow,
    DetectionSettings,
    Direction,
    Method,
    Metric,
    Rule,
    ScoreResult,
    Severity,
    SkipReason,
    Targets,
)
from anometrics.detect.zero_conversion import zero_conversion_anomaly

__all__ = [
    "ABSOLUTE_FLOORS",
    "CONVERSION_METRICS",
    "CRITICAL_DROP_RATIO",
    "CRITICAL_SPIKE_RATIO",
    "CRITICAL_Z",
    "MAD_SCALE",
    "MAX_EXCLUDED",
    "RATIO_CRITICAL_METRICS",
    "RELATIVE_FLOOR",
    "VOLUME_METRICS",
    "Anomaly",
    "CampaignActivity",
    "DayRow",
    "DetectionSettings",
    "Direction",
    "Method",
    "Metric",
    "Rule",
    "Score",
    "ScoreResult",
    "Severity",
    "SkipReason",
    "Targets",
    "centre_and_spread",
    "is_bad",
    "passes_min_volume",
    "score_campaign",
    "score_value",
    "select_baseline",
    "severity_for",
    "spread_floor",
    "targets_for",
    "value",
    "zero_conversion_anomaly",
]
