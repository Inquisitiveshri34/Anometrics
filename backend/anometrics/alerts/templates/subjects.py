"""Email subjects (alert-message-spec §8.1)."""

from __future__ import annotations

from anometrics.alerts.templates.context import AnomalyView
from anometrics.alerts.templates.phrases import METRIC_LABELS, format_value, short_change

MAX_CAMPAIGN_CHARS = 60


def shorten(name: str, limit: int = MAX_CAMPAIGN_CHARS) -> str:
    """The campaign name cut to `limit` characters, ending in `…` when it was cut."""
    if len(name) <= limit:
        return name
    return name[: limit - 1].rstrip() + "…"


def subject_phrase(anomaly: AnomalyView, currency: str) -> str:
    """`spend 3.2× normal`, `no conversions recorded`, `cost per click up to ₹14.76`."""
    if anomaly.rule == "zero_conversion":
        return "no conversions recorded"
    label = METRIC_LABELS[anomaly.metric].lower()
    if anomaly.metric in ("ctr", "cpc", "cvr", "cpa"):
        word = "up to" if anomaly.direction == "spike" else "down to"
        return f"{label} {word} {format_value(anomaly.metric, anomaly.observed, currency)}"
    return f"{label} {short_change(anomaly)}"


def email_subject(
    severity: str, campaign_name: str, anomaly: AnomalyView, currency: str, *, update: bool
) -> str:
    """`[Critical] Campaign X: spend 3.2× normal`, prefixed `Update: ` when severity increased."""
    subject = (
        f"[{severity.capitalize()}] {shorten(campaign_name)}: {subject_phrase(anomaly, currency)}"
    )
    return f"Update: {subject}" if update else subject
