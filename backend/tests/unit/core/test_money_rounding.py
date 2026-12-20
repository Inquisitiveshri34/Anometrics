"""Money leaves the API in the currency's minor unit (#14)."""

from __future__ import annotations

import math
from decimal import Decimal

import pytest

from anometrics.core.money import minor_unit_digits, round_money
from anometrics.services.dashboard import _KPI_SPECS, _kpi


@pytest.mark.parametrize(
    ("currency", "digits"),
    [("INR", 2), ("USD", 2), ("inr", 2), ("JPY", 0), ("KRW", 0), ("KWD", 3), ("BHD", 3)],
)
def test_minor_unit_digits(currency: str, digits: int) -> None:
    assert minor_unit_digits(currency) == digits


@pytest.mark.parametrize(
    ("value", "currency", "expected"),
    [
        (-18631.460000000006, "INR", -18631.46),  # the number in issue #14
        (0.1 + 0.2, "INR", 0.3),
        (65438.59 - 84070.05, "INR", -18631.46),
        (1.005, "USD", 1.01),  # half-up on the decimal text, like format_money
        (2.5, "JPY", 3.0),
        (1234.5678, "KWD", 1234.568),
        (Decimal("12.345"), "INR", 12.35),
        (0.0, "INR", 0.0),
    ],
)
def test_round_money(value: float | Decimal, currency: str, expected: float) -> None:
    assert round_money(value, currency) == expected


def test_a_tiny_negative_amount_does_not_become_negative_zero() -> None:
    result = round_money(-1e-12, "INR")
    assert result == 0.0 and math.copysign(1.0, result) == 1.0


def test_non_finite_numbers_pass_through() -> None:
    assert math.isinf(round_money(math.inf, "INR"))
    assert math.isnan(round_money(math.nan, "INR"))


def test_the_kpi_change_from_issue_14_has_no_float_noise() -> None:
    current, previous = 65438.59, 84070.05
    assert current - previous == -18631.460000000006  # what the API used to send

    cost = next(spec for spec in _KPI_SPECS if spec.key == "cost")
    kpi = _kpi(cost, current, previous, "INR")
    assert kpi.change_abs == -18631.46
    assert (kpi.value, kpi.previous) == (65438.59, 84070.05)
    assert kpi.direction == "down" and kpi.is_good  # spend went down


def test_equal_spend_reads_as_flat_even_when_the_floats_differ() -> None:
    cost = next(spec for spec in _KPI_SPECS if spec.key == "cost")
    kpi = _kpi(cost, 0.1 + 0.2, 0.3, "INR")
    assert kpi.change_abs == 0.0 and kpi.direction == "flat"


def test_counts_and_ratios_are_not_rounded_as_money() -> None:
    clicks = next(spec for spec in _KPI_SPECS if spec.key == "clicks")
    assert _kpi(clicks, 100.123, 90.0, "INR").value == 100.123
