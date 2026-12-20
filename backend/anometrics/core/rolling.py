"""Rolling manifests: `date_range: {rolling_days: N, end: yesterday}` resolved for one day.

A rolling manifest describes a dataset that always ends the day before the date it is generated
or loaded on. `resolve_rolling` turns it into an ordinary manifest (concrete `date_range`,
`generator.days`, anomaly `start` dates, and a seed that depends on the date), so everything
downstream sees a fixed one.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
from typing import Any

ROLLING_END = "yesterday"


def is_rolling(data: dict[str, Any]) -> bool:
    date_range = data.get("date_range")
    return isinstance(date_range, dict) and "rolling_days" in date_range


def resolve_rolling(data: dict[str, Any], today: date) -> dict[str, Any]:
    """Return a copy of `data` with the rolling parts resolved for `today`.

    Raises `ValueError` when the rolling block or an anomaly offset is malformed.
    """
    date_range = data["date_range"]
    days = date_range["rolling_days"]
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise ValueError(f"rolling_days must be a whole number >= 1, got {days!r}")
    if date_range.get("end") != ROLLING_END:
        raise ValueError(f"a rolling date_range needs end: {ROLLING_END}")

    end = today - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    out = copy.deepcopy(data)
    out["date_range"] = {"start": start.isoformat(), "end": end.isoformat()}

    generator = out.get("generator")
    if isinstance(generator, dict):
        generator["days"] = days
        if isinstance(generator.get("seed"), int):
            generator["seed"] += today.toordinal()

    for index, anomaly in enumerate(out.get("injected_anomalies") or []):
        if "days_before_end" not in anomaly:
            continue
        offset = anomaly.pop("days_before_end")
        if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset < days:
            raise ValueError(
                f"injected_anomalies[{index}].days_before_end must be a whole number "
                f"between 0 and {days - 1}, got {offset!r}"
            )
        anomaly["start"] = (end - timedelta(days=offset)).isoformat()
    return out
