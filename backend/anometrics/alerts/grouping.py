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


# Ratio metrics (D26, OD6): CPA and CVR amplify count noise, so they never open an alert, set its
# severity or lead its headline. They are kept as evidence, and only behind one of these anchors.
RATIO_METRICS: frozenset[Metric] = frozenset({Metric.CPA, Metric.CVR})
ANCHOR_METRICS: frozenset[Metric] = frozenset(
    {Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CONVERSIONS}
)


class Flagged(Protocol):
    """Anything that carries a metric and a severity (an anomaly or a stored anomaly row)."""

    @property
    def metric(self) -> Metric: ...

    @property
    def severity(self) -> Severity: ...


def group_members[T: Flagged](items: Sequence[T]) -> list[T]:
    """The anomalies that belong to the alert of a campaign-day; empty when there is no alert.

    Anything but CPA and CVR can open an alert. CPA and CVR join it only as evidence, and only when
    cost, clicks, impressions or conversions of the same day is anomalous too.
    """
    driving = [item for item in items if item.metric not in RATIO_METRICS]
    if not driving:
        return []
    anchored = any(item.metric in ANCHOR_METRICS for item in items)
    return [item for item in items if anchored or item.metric not in RATIO_METRICS]


def _drivers[T: Flagged](items: Sequence[T]) -> Sequence[T]:
    """The items allowed to set severity and the headline (never CPA or CVR evidence)."""
    return [item for item in items if item.metric not in RATIO_METRICS] or items


def max_severity(items: Sequence[Flagged]) -> Severity:
    """The highest severity among `items` (at least one is required); CPA/CVR never raise it."""
    if not items:
        raise ValueError("no anomalies to group")
    return max((item.severity for item in _drivers(items)), key=SEVERITY_RANK.__getitem__)


def headline_anomaly[T: Flagged](items: Sequence[T]) -> T:
    """Pick the anomaly that leads the alert: highest severity, then metric priority."""
    if not items:
        raise ValueError("no anomalies to group")
    return min(
        _drivers(items), key=lambda a: (-SEVERITY_RANK[a.severity], _PRIORITY_RANK[a.metric])
    )


def should_notify(previous_severity: Severity | None, new_severity: Severity) -> bool:
    """Notify for a new alert (no previous severity) or when the severity went up."""
    if previous_severity is None:
        return True
    return SEVERITY_RANK[new_severity] > SEVERITY_RANK[previous_severity]
