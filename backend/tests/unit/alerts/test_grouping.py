"""Grouping rules: which anomaly leads the alert, and when a change is worth a notification."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import pytest

from anometrics.alerts.grouping import (
    METRIC_PRIORITY,
    headline_anomaly,
    max_severity,
    should_notify,
)
from anometrics.detect.types import Metric, Severity


@dataclass(frozen=True)
class Flag:
    metric: Metric
    severity: Severity


def test_priority_order_is_the_documented_one() -> None:
    assert [m.value for m in METRIC_PRIORITY] == [
        "cost", "conversions", "clicks", "cpa", "cpc", "cvr", "ctr", "impressions",
    ]  # fmt: skip


def test_highest_severity_wins_over_metric_priority() -> None:
    flags = [Flag(Metric.COST, Severity.WARNING), Flag(Metric.IMPRESSIONS, Severity.CRITICAL)]
    assert headline_anomaly(flags).metric is Metric.IMPRESSIONS


def test_equal_severity_falls_back_to_metric_priority() -> None:
    flags = [Flag(m, Severity.CRITICAL) for m in reversed(METRIC_PRIORITY)]
    assert headline_anomaly(flags).metric is Metric.COST


@pytest.mark.parametrize("position", range(len(METRIC_PRIORITY) - 1))
def test_every_adjacent_pair_in_the_tie_break_order(position: int) -> None:
    higher, lower = METRIC_PRIORITY[position], METRIC_PRIORITY[position + 1]
    for pair in ([higher, lower], [lower, higher]):
        flags = [Flag(m, Severity.WARNING) for m in pair]
        assert headline_anomaly(flags).metric is higher


def test_headline_of_a_single_anomaly_is_that_anomaly() -> None:
    only = Flag(Metric.CTR, Severity.INFO)
    assert headline_anomaly([only]) is only


def test_max_severity_is_the_highest() -> None:
    flags = [Flag(Metric.CPC, Severity.INFO), Flag(Metric.COST, Severity.WARNING)]
    assert max_severity(flags) is Severity.WARNING
    assert max_severity([Flag(Metric.COST, Severity.CRITICAL)] + flags) is Severity.CRITICAL


def test_nothing_to_group_is_an_error() -> None:
    with pytest.raises(ValueError):
        headline_anomaly([])
    with pytest.raises(ValueError):
        max_severity([])


@pytest.mark.parametrize("new", list(Severity))
def test_a_new_alert_always_notifies(new: Severity) -> None:
    assert should_notify(None, new) is True


_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}


@pytest.mark.parametrize(("previous", "new"), list(product(Severity, Severity)))
def test_existing_alert_notifies_only_when_severity_increases(
    previous: Severity, new: Severity
) -> None:
    assert should_notify(previous, new) is (_RANK[new] > _RANK[previous])
