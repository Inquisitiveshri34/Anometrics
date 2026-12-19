"""Minimal alert wording (pure). PR-20 replaces this with the full message templates."""

from __future__ import annotations

from datetime import date

from anometrics.detect.types import Direction, Metric, Rule

WHAT_TO_CHECK = "See the alert details."

METRIC_LABELS: dict[Metric, str] = {
    Metric.COST: "Spend",
    Metric.CLICKS: "Clicks",
    Metric.IMPRESSIONS: "Impressions",
    Metric.CTR: "Click-through rate",
    Metric.CPC: "Cost per click",
    Metric.CONVERSIONS: "Conversions",
    Metric.CVR: "Conversion rate",
    Metric.CPA: "Cost per conversion",
}


def format_date(day: date) -> str:
    """`25 Jan 2026`."""
    return f"{day.day} {day:%b} {day.year}"


def _number(value: float) -> str:
    if value == int(value) and abs(value) >= 100:
        return f"{int(value):,}"
    if abs(value) >= 100:
        return f"{value:,.0f}"
    if abs(value) >= 1:
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:.3g}"


def headline(
    *,
    metric: Metric,
    direction: Direction,
    rule: Rule,
    observed: float,
    baseline: float,
    ratio: float | None,
    campaign_name: str,
    metric_date: date,
) -> str:
    """One plain sentence naming the metric, both numbers, the campaign and the date."""
    when = format_date(metric_date)
    if rule is Rule.ZERO_CONVERSION:
        return (
            f"No conversions were recorded for {campaign_name} on {when}; "
            f"it usually gets about {_number(baseline)} a day."
        )
    label = METRIC_LABELS[metric]
    numbers = f"{_number(observed)} vs {_number(baseline)}"
    if direction is Direction.SPIKE:
        level = f"{ratio:.1f}× the usual level" if ratio is not None else "unusually high"
        return f"{label} is {level} for {campaign_name} ({numbers}) on {when}."
    return (
        f"{label} fell to {_number(observed)} from a usual {_number(baseline)} "
        f"for {campaign_name} on {when}."
    )
