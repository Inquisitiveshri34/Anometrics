"""Conversion lag: how much of a day's final conversions is visible 0..3 days later."""

from __future__ import annotations

from collections.abc import Sequence

SNAPSHOTS = 4


def cumulative_shares(lag_profile: Sequence[float]) -> list[float]:
    """Cumulative share revealed on day 0..3 after the metric date; the last one is exactly 1."""
    if not lag_profile or len(lag_profile) > SNAPSHOTS:
        raise ValueError(f"lag_profile needs 1 to {SNAPSHOTS} entries, got {len(lag_profile)}")
    shares: list[float] = []
    running = 0.0
    for index in range(SNAPSHOTS):
        if index >= len(lag_profile) - 1:
            shares.append(1.0)
            continue
        running += lag_profile[index]
        shares.append(min(running, 1.0))
    return shares


def revealed_conversions(
    conversions: float, lag_profile: Sequence[float]
) -> tuple[float, float, float, float]:
    """`conv_revealed_d0..d3`: cumulative, 2 decimals, and `d3` equals the final value."""
    d0, d1, d2, _ = (round(conversions * share, 2) for share in cumulative_shares(lag_profile))
    return (d0, d1, d2, round(float(conversions), 2))
