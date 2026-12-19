"""The Details line: statistics for the reader who wants the numbers (spec §3, W9)."""

from __future__ import annotations

from anometrics.alerts.templates.context import AnomalyView
from anometrics.alerts.templates.phrases import format_value
from anometrics.core.formatting import MINUS, format_date_range

_METHOD_WORDS = {
    "zscore": "average and standard deviation",
    "mad": "median and median absolute deviation",
}


def _threshold(value: float) -> str:
    return f"{value:g}" if value != int(value) else f"{value:.1f}"


def details_line(anomaly: AnomalyView, currency: str) -> str:
    """`Compared with 14 days (2–15 Dec 2026) · average ₹3,880 · typical variation ₹420 · …`."""
    usual = "median" if anomaly.method == "mad" else "average"
    z = f"{abs(anomaly.z_score):.1f}"
    z = f"{MINUS}{z}" if anomaly.z_score < 0 and z != "0.0" else z
    parts = [
        f"Compared with {anomaly.baseline_days} days "
        f"({format_date_range(anomaly.window_start, anomaly.window_end)})",
        f"{usual} {format_value(anomaly.metric, anomaly.baseline, currency)}",
        f"typical variation {format_value(anomaly.metric, anomaly.spread_effective, currency)}",
        f"z-score {z} (alerts start at {_threshold(anomaly.threshold)})",
        f"method: {_METHOD_WORDS.get(anomaly.method, anomaly.method)}",
    ]
    return " · ".join(parts)
