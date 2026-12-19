from __future__ import annotations

from datetime import date

import pytest

from anometrics.core.formatting import (
    format_change_pct,
    format_count,
    format_date,
    format_money,
    format_percent,
)


@pytest.mark.parametrize(
    ("value", "currency", "expected"),
    [
        (0, "INR", "₹0.00"),
        (99.994, "INR", "₹99.99"),
        (99.995, "INR", "₹100"),
        (100, "INR", "₹100"),
        (12_34_56_789, "INR", "₹12,34,56,789"),
        (1_234_567, "USD", "$1,234,567"),
        (-1500, "INR", "\u2212₹1,500"),
        (50, "EUR", "€50.00"),
        (50, "CHF", "CHF\u00a050.00"),
    ],
)
def test_format_money_edges(value, currency, expected):
    assert format_money(value, currency) == expected


def test_format_count_fractions():
    assert format_count(12) == "12"
    assert format_count(12.0) == "12"
    assert format_count(3.5) == "3.5"
    assert format_count(1234.5) == "1,234.5"
    assert format_count(0) == "0"


def test_format_percent_and_change_edges():
    assert format_percent(0) == "0.00%"
    assert format_percent(0.0099) == "0.99%"
    assert format_percent(0.01) == "1.0%"
    assert format_change_pct(0) == "0.0%"
    assert format_change_pct(0.00001) == "0.0%"
    assert format_change_pct(1.0913) == "+109.1%"


def test_format_date_pads_nothing():
    assert format_date(date(2026, 1, 5)) == "5 Jan 2026"
