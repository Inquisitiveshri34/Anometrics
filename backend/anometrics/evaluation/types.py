"""Evaluation types (PR-25 brief §4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Label:
    anomaly_id: str
    account: str
    campaign: str
    metric: str
    type: str
    start_date: date
    end_date: date
    expected_severity: str | None


@dataclass(frozen=True)
class Detection:
    account: str
    campaign: str
    metric: str
    rule: str
    metric_date: date
    run_date: date  # the simulated "today" when it was first raised
    severity: str


@dataclass
class MatchResult:
    matched: dict[str, list[Detection]]  # anomaly_id -> detections that match any of its labels
    unmatched: list[Detection]


@dataclass(frozen=True)
class Metrics:
    precision: float | None
    recall_all: float | None
    recall_major: float | None
    f1: float | None
    median_delay_days: float | None
    false_alarms_per_campaign_month: float
    severity_agreement: float | None
    user_false_positives: int
