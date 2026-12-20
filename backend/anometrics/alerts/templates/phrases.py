"""Words and numbers for alert text (alert-message-spec §4, §4.1). Pure functions."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from anometrics.alerts.templates.context import AnomalyView
from anometrics.core.formatting import format_count, format_money, format_percent

# Capitalised for the start of a sentence; `.lower()` is used mid-sentence.
METRIC_LABELS: dict[str, str] = {
    "cost": "Spend",
    "clicks": "Clicks",
    "impressions": "Impressions",
    "ctr": "Click-through rate",
    "cpc": "Cost per click",
    "conversions": "Conversions",
    "cvr": "Conversion rate",
    "cpa": "Cost per conversion",
}

_MONEY = ("cost", "cpc", "cpa")
_PERCENT = ("ctr", "cvr")

# Ratio metrics read as "rose to X from a usual Y"; the rest use multiples and percentages.
RATIO_METRICS = ("ctr", "cpc", "cvr", "cpa")

MULTIPLE_FROM = 1.5


def _half_up(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_value(metric: str, value: float, currency: str) -> str:
    """A metric value for display: money, percentage or count."""
    if metric in _MONEY:
        return format_money(value, currency)
    if metric in _PERCENT:
        return format_percent(value)
    return format_count(value)


def window_words(anomaly: AnomalyView) -> str:
    """`14-day average` (z-score) or `usual level over the last 14 days` (MAD)."""
    if anomaly.method == "mad":
        return f"usual level over the last {anomaly.baseline_days} days"
    return f"{anomaly.baseline_days}-day average"


def multiple(ratio: float) -> str:
    """`3.2×` (one decimal, half up)."""
    return f"{Decimal(str(ratio)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}×"


def change_phrase(anomaly: AnomalyView) -> str:
    """Spec §4.1: `3.2× the 14-day average`, `38% above the …` or `89% below the …`."""
    words = window_words(anomaly)
    ratio = anomaly.ratio
    if ratio is None:
        ratio = anomaly.observed / anomaly.baseline if anomaly.baseline else 1.0
    if anomaly.direction == "spike":
        if ratio >= MULTIPLE_FROM:
            return f"{multiple(ratio)} the {words}"
        return f"{_half_up((ratio - 1) * 100)}% above the {words}"
    return f"{_half_up((1 - ratio) * 100)}% below the {words}"


def short_change(anomaly: AnomalyView) -> str:
    """The change as used in subjects: `3.2× normal`, `38% above normal`, `89% below normal`."""
    ratio = anomaly.ratio
    if ratio is None:
        ratio = anomaly.observed / anomaly.baseline if anomaly.baseline else 1.0
    if anomaly.direction == "spike":
        if ratio >= MULTIPLE_FROM:
            return f"{multiple(ratio)} normal"
        return f"{_half_up((ratio - 1) * 100)}% above normal"
    return f"{_half_up((1 - ratio) * 100)}% below normal"
