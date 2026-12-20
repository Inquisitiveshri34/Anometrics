"""Settings grids (FR-26): `quick` is the defaults only, `default` is the full grid of 36."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

METHODS = ("zscore", "mad")
WINDOWS = (7, 14, 28)
THRESHOLDS = (2.5, 3.0, 3.5)
ZERO_CONV_MIN_BASELINES = (3, 5)


@dataclass(frozen=True)
class GridPoint:
    method: str
    window_days: int
    threshold: float
    zero_conv_min_baseline: int
    label: str = ""


DEFAULTS = GridPoint("zscore", 14, 3.5, 3)
# Ratio metrics (cpa, cvr) are evidence only in the real alert code (D26), so every point is "C".
VARIANTS = (
    GridPoint("zscore", 14, 3.0, 3, "C@3.0"),
    GridPoint("zscore", 14, 3.5, 3, "C@3.5"),
)


def build_grid(name: str) -> list[GridPoint]:
    if name == "quick":
        return [DEFAULTS]
    if name == "variants":
        return list(VARIANTS)
    if name == "default":
        return [
            GridPoint(method, window, threshold, baseline)
            for method, window, threshold, baseline in product(
                METHODS, WINDOWS, THRESHOLDS, ZERO_CONV_MIN_BASELINES
            )
        ]
    raise ValueError(f"unknown grid {name!r}: use 'default', 'quick' or 'variants'")
