"""Centre, spread, floor and score (detection-method §5)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from anometrics.detect.types import (
    ABSOLUTE_FLOORS,
    MAD_SCALE,
    RELATIVE_FLOOR,
    Direction,
    Method,
    Metric,
)


def centre_and_spread(values: Sequence[float], method: Method) -> tuple[float, float]:
    """Return (centre, spread): mean/sample SD, or median/scaled MAD."""
    arr = np.asarray(values, dtype=float)
    if method is Method.ZSCORE:
        spread = float(np.std(arr, ddof=1)) if arr.size >= 2 else 0.0
        return float(np.mean(arr)), spread
    median = float(np.median(arr))
    return median, MAD_SCALE * float(np.median(np.abs(arr - median)))


def spread_floor(metric: Metric, centre: float) -> float:
    return max(RELATIVE_FLOOR * abs(centre), ABSOLUTE_FLOORS[metric])


@dataclass(frozen=True, slots=True)
class Score:
    observed: float
    baseline: float
    spread: float
    spread_effective: float
    z: float
    ratio: float | None  # observed / baseline; None when baseline == 0 or not finite
    direction: Direction  # SPIKE if observed > baseline else DROP


def score_value(
    observed: float, window_values: Sequence[float], metric: Metric, method: Method
) -> Score | None:
    """Score ``observed`` against the window, or return None when it cannot be scored.

    None means "missing" (like an undefined ratio, detection-method §3.2): empty or
    non-finite inputs, or a zero effective spread (only cpc/cpa with a zero baseline,
    where the relative floor is 0). A Score never holds inf or nan.
    """
    if not window_values or not math.isfinite(observed):
        return None
    if not all(math.isfinite(v) for v in window_values):
        return None
    baseline, spread = centre_and_spread(window_values, method)
    effective = max(spread, spread_floor(metric, baseline))
    if not (math.isfinite(effective) and effective > 0):
        return None
    z = (observed - baseline) / effective
    if not math.isfinite(z):
        return None
    ratio = None if baseline == 0 else observed / baseline
    if ratio is not None and not math.isfinite(ratio):
        ratio = None  # overflow (tiny baseline): treat the ratio as missing, never inf
    return Score(
        observed=observed,
        baseline=baseline,
        spread=spread,
        spread_effective=effective,
        z=z,
        ratio=ratio,
        direction=Direction.SPIKE if observed > baseline else Direction.DROP,
    )
