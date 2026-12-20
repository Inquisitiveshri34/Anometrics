"""Grouping rules: which anomaly leads the alert, and when a change is worth a notification."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import pytest

from anometrics.alerts.grouping import (
    METRIC_PRIORITY,
    RATIO_METRICS,
    group_members,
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
    # CPA and CVR never lead (D26): next to a metric that is not a ratio, the other one leads.
    expected = lower if higher in RATIO_METRICS and lower not in RATIO_METRICS else higher
    for pair in ([higher, lower], [lower, higher]):
        flags = [Flag(m, Severity.WARNING) for m in pair]
        assert headline_anomaly(flags).metric is expected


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


# -- ratio metrics are evidence only (D26, OD6) -----------------------------------------------


@pytest.mark.parametrize("ratio", [Metric.CPA, Metric.CVR])
def test_a_ratio_metric_alone_makes_no_alert(ratio: Metric) -> None:
    assert group_members([Flag(ratio, Severity.CRITICAL)]) == []
    assert (
        group_members([Flag(Metric.CPA, Severity.CRITICAL), Flag(Metric.CVR, Severity.INFO)]) == []
    )


@pytest.mark.parametrize(
    "anchor", [Metric.COST, Metric.CLICKS, Metric.IMPRESSIONS, Metric.CONVERSIONS]
)
def test_cost_and_cpa_on_the_same_day_make_one_alert_showing_both(anchor: Metric) -> None:
    flags = [Flag(Metric.CPA, Severity.CRITICAL), Flag(anchor, Severity.WARNING)]
    assert group_members(flags) == flags


@pytest.mark.parametrize("other", [Metric.CPC, Metric.CTR])
def test_cpc_or_ctr_alone_still_opens_an_alert_but_does_not_anchor_ratio_evidence(
    other: Metric,
) -> None:
    kept = group_members([Flag(Metric.CPA, Severity.CRITICAL), Flag(other, Severity.WARNING)])
    assert [f.metric for f in kept] == [other]


def test_a_ratio_metric_never_raises_severity_or_leads_the_headline() -> None:
    flags = [Flag(Metric.CPA, Severity.CRITICAL), Flag(Metric.COST, Severity.WARNING)]
    assert max_severity(flags) is Severity.WARNING
    assert headline_anomaly(flags).metric is Metric.COST
