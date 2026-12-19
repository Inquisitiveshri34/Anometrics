"""Property tests P2 (scale), P3 (shift) and P4 (flat series) from detection-method."""

from __future__ import annotations

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from anometrics.detect import Method, Metric, score_value, spread_floor
from anometrics.detect.scoring import centre_and_spread
from anometrics.detect.types import DetectionSettings

WINDOW = st.lists(
    st.floats(min_value=100, max_value=10_000, allow_nan=False), min_size=14, max_size=14
)
OBSERVED = st.floats(min_value=0, max_value=50_000, allow_nan=False)
METHODS = st.sampled_from([Method.ZSCORE, Method.MAD])


def _floor_free(window: list[float], method: Method, metric: Metric = Metric.COST) -> bool:
    centre, spread = centre_and_spread(window, method)
    return spread > spread_floor(metric, centre) * 1.001


@settings(max_examples=80, deadline=None)
@given(WINDOW, OBSERVED, st.floats(min_value=0.1, max_value=100), METHODS)
def test_p2_scale_invariance(
    window: list[float], observed: float, k: float, method: Method
) -> None:
    scaled = [x * k for x in window]
    assume(_floor_free(window, method) and _floor_free(scaled, method))
    a = score_value(observed, window, Metric.COST, method)
    b = score_value(observed * k, scaled, Metric.COST, method)
    assert b.z == pytest.approx(a.z, rel=1e-6, abs=1e-6)


@settings(max_examples=80, deadline=None)
@given(WINDOW, OBSERVED, st.floats(min_value=-50, max_value=5_000), METHODS)
def test_p3_shift_invariance(
    window: list[float], observed: float, c: float, method: Method
) -> None:
    shifted = [x + c for x in window]
    assume(_floor_free(window, method) and _floor_free(shifted, method))
    a = score_value(observed, window, Metric.COST, method)
    b = score_value(observed + c, shifted, Metric.COST, method)
    assert b.z == pytest.approx(a.z, rel=1e-6, abs=1e-6)


@settings(max_examples=80, deadline=None)
@given(
    st.floats(min_value=1, max_value=100_000, allow_nan=False),
    st.floats(min_value=-0.99, max_value=0.99),
    METHODS,
)
def test_p4_flat_series_below_floor_change_never_flags(
    level: float, frac: float, method: Method
) -> None:
    window = [level] * 14
    floor = spread_floor(Metric.COST, level)
    delta = frac * DetectionSettings().threshold * floor
    result = score_value(level + delta, window, Metric.COST, method)
    assert result.spread == pytest.approx(0, abs=1e-6 * level)
    assert abs(result.z) < DetectionSettings().threshold
