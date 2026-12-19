"""Grouping rules for one alert per campaign per day (pure: no database, no I/O)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from anometrics.detect.types import Metric, Severity

SEVERITY_RANK: dict[Severity, int] = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}

# Which anomaly leads the alert when severities tie: money first, then outcomes, then reach.
METRIC_PRIORITY: tuple[Metric, ...] = (
    Metric.COST,
    Metric.CONVERSIONS,
    Metric.CLICKS,
    Metric.CPA,
    Metric.CPC,
    Metric.CVR,
    Metric.CTR,
    Metric.IMPRESSIONS,
)
_PRIORITY_RANK = {metric: i for i, metric in enumerate(METRIC_PRIORITY)}


class Flagged(Protocol):
    """Anything that carries a metric and a severity (an anomaly or a stored anomaly row)."""

    @property
    def metric(self) -> Metric: ...

    @property
    def severity(self) -> Severity: ...


def max_severity(items: Sequence[Flagged]) -> Severity:
    """The highest severity among `items` (at least one is required)."""
    if not items:
        raise ValueError("no anomalies to group")
    return max((item.severity for item in items), key=SEVERITY_RANK.__getitem__)


def headline_anomaly[T: Flagged](items: Sequence[T]) -> T:
    """Pick the anomaly that leads the alert: highest severity, then metric priority."""
    if not items:
        raise ValueError("no anomalies to group")
    return min(items, key=lambda a: (-SEVERITY_RANK[a.severity], _PRIORITY_RANK[a.metric]))


def should_notify(previous_severity: Severity | None, new_severity: Severity) -> bool:
    """Notify for a new alert (no previous severity) or when the severity went up."""
    if previous_severity is None:
        return True
    return SEVERITY_RANK[new_severity] > SEVERITY_RANK[previous_severity]
