"""Match detections to labelled anomalies (manifest spec §7.2, brief §4)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta

from anometrics.evaluation.types import Detection, Label, MatchResult

ONE_DAY = timedelta(days=1)
LEVEL_SHIFT = "level_shift"
ZERO_OUT = "zero_out"
ZERO_CONVERSION_RULE = "zero_conversion"


def label_matches(detection: Detection, label: Label) -> bool:
    if detection.account != label.account or detection.campaign != label.campaign:
        return False
    metric_ok = detection.metric == label.metric or (
        label.type == ZERO_OUT and detection.rule == ZERO_CONVERSION_RULE
    )
    if not metric_ok:
        return False
    # A planned level shift only counts for its first two days; later alerts are persistence.
    effective_end = (
        min(label.end_date, label.start_date + ONE_DAY)
        if label.type == LEVEL_SHIFT
        else label.end_date
    )
    return label.start_date <= detection.metric_date <= effective_end + ONE_DAY


def match(detections: Iterable[Detection], labels: Iterable[Label]) -> MatchResult:
    label_list = list(labels)
    matched: dict[str, list[Detection]] = {}
    unmatched: list[Detection] = []
    for detection in detections:
        anomaly_ids = {label.anomaly_id for label in label_list if label_matches(detection, label)}
        if not anomaly_ids:
            unmatched.append(detection)
            continue
        for anomaly_id in sorted(anomaly_ids):
            matched.setdefault(anomaly_id, []).append(detection)
    return MatchResult(matched, unmatched)


RATIO_METRICS = frozenset({"cpa", "cvr"})
ANCHOR_METRICS = frozenset({"cost", "clicks", "impressions", "conversions"})


def keep_ratio_as_evidence_only(detections: Iterable[Detection]) -> list[Detection]:
    """Drop `cpa`/`cvr` detections that have no anchor metric anomalous on the same campaign-day.

    A ratio metric then never opens an alert: it is kept (as evidence) only when cost, clicks,
    impressions or conversions of the same campaign and day are anomalous too.
    """
    items = list(detections)
    anchored = {(d.account, d.campaign, d.metric_date) for d in items if d.metric in ANCHOR_METRICS}
    return [
        d
        for d in items
        if d.metric not in RATIO_METRICS or (d.account, d.campaign, d.metric_date) in anchored
    ]
