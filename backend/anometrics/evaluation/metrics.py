"""Precision, recall, delay, false alarms and severity agreement (brief §4)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from statistics import median

from anometrics.evaluation.types import Detection, Label, MatchResult, Metrics

SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}
ZERO_OUT = "zero_out"


def _alert_key(detection: Detection) -> tuple[str, str, object]:
    return (detection.account, detection.campaign, detection.metric_date)


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def alert_outcomes(
    result: MatchResult,
) -> tuple[set[tuple[str, str, object]], set[tuple[str, str, object]]]:
    """(true-positive alerts, false-positive alerts); an alert is a (account, campaign, date)."""
    true_positive = {_alert_key(d) for ds in result.matched.values() for d in ds}
    all_alerts = true_positive | {_alert_key(d) for d in result.unmatched}
    return true_positive, all_alerts - true_positive


def summarise(
    result: MatchResult,
    labels: Iterable[Label],
    *,
    campaign_months: float,
    user_false_positives: int = 0,
) -> Metrics:
    label_list = list(labels)
    true_positive, false_positive = alert_outcomes(result)
    alerts = len(true_positive) + len(false_positive)
    precision = _ratio(len(true_positive), alerts)

    anomaly_ids = {label.anomaly_id for label in label_list}
    major_ids = {label.anomaly_id for label in label_list if label.expected_severity == "critical"}
    found = {anomaly_id for anomaly_id in anomaly_ids if result.matched.get(anomaly_id)}
    recall_all = _ratio(len(found), len(anomaly_ids))
    recall_major = _ratio(len(found & major_ids), len(major_ids))

    f1 = (
        2 * precision * recall_all / (precision + recall_all)
        if precision is not None and recall_all is not None and (precision + recall_all) > 0
        else None
    )

    starts: dict[str, date] = {}
    for label in label_list:
        starts[label.anomaly_id] = min(
            label.start_date, starts.get(label.anomaly_id, label.start_date)
        )
    delays = [
        (min(d.run_date for d in result.matched[anomaly_id]) - starts[anomaly_id]).days
        for anomaly_id in sorted(found)
    ]
    median_delay = float(median(delays)) if delays else None

    expected: dict[str, str] = {}
    for label in label_list:
        if label.expected_severity:
            expected.setdefault(label.anomaly_id, label.expected_severity)
    agree = [
        max(
            (d.severity for d in result.matched[anomaly_id]),
            key=lambda s: SEVERITY_ORDER.get(s, -1),
        )
        == severity
        for anomaly_id, severity in expected.items()
        if result.matched.get(anomaly_id)
    ]
    severity_agreement = sum(agree) / len(agree) if agree else None

    return Metrics(
        precision=precision,
        recall_all=recall_all,
        recall_major=recall_major,
        f1=f1,
        median_delay_days=median_delay,
        false_alarms_per_campaign_month=len(false_positive) / campaign_months
        if campaign_months > 0
        else 0.0,
        severity_agreement=severity_agreement,
        user_false_positives=user_false_positives,
    )


@dataclass(frozen=True)
class MetricBreakdown:
    metric: str
    detections: int
    true_positives: int
    precision: float | None
    severity_checked: int
    severity_agreement: float | None


def by_metric(result: MatchResult, labels: Iterable[Label]) -> list[MetricBreakdown]:
    """Detection-level precision and severity agreement per metric (decision OD6)."""
    expected: dict[str, str] = {}
    for label in labels:
        if label.expected_severity:
            expected.setdefault(label.anomaly_id, label.expected_severity)
    stats: dict[str, list[int]] = {}  # metric -> [detections, tp, severity checked, agreed]
    for detection in result.unmatched:
        stats.setdefault(detection.metric, [0, 0, 0, 0])[0] += 1
    for anomaly_id, detections in result.matched.items():
        for detection in detections:
            row = stats.setdefault(detection.metric, [0, 0, 0, 0])
            row[0] += 1
            row[1] += 1
            if anomaly_id in expected:
                row[2] += 1
                row[3] += int(detection.severity == expected[anomaly_id])
    return [
        MetricBreakdown(
            metric, row[0], row[1], _ratio(row[1], row[0]), row[2], _ratio(row[3], row[2])
        )
        for metric, row in sorted(stats.items())
    ]
