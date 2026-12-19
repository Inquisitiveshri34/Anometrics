"""Bad directions and severity (detection-method §6)."""

from __future__ import annotations

from anometrics.detect.types import (
    CRITICAL_DROP_RATIO,
    CRITICAL_SPIKE_RATIO,
    CRITICAL_Z,
    RATIO_CRITICAL_METRICS,
    Direction,
    Metric,
    Severity,
)

_BAD_ON_SPIKE = frozenset({Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CPC, Metric.CPA})
_BAD_ON_DROP = frozenset(
    {Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CTR, Metric.CONVERSIONS, Metric.CVR}
)


def is_bad(metric: Metric, direction: Direction) -> bool:
    """True when a move in ``direction`` is bad news for ``metric``."""
    bad = _BAD_ON_SPIKE if direction is Direction.SPIKE else _BAD_ON_DROP
    return metric in bad


def severity_for(metric: Metric, direction: Direction, z: float, ratio: float | None) -> Severity:
    if not is_bad(metric, direction):
        return Severity.INFO
    if abs(z) >= CRITICAL_Z:
        return Severity.CRITICAL
    if metric in RATIO_CRITICAL_METRICS and ratio is not None:
        if direction is Direction.SPIKE and ratio >= CRITICAL_SPIKE_RATIO:
            return Severity.CRITICAL
        if direction is Direction.DROP and ratio <= CRITICAL_DROP_RATIO:
            return Severity.CRITICAL
    return Severity.WARNING
