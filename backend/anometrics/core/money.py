"""Money helpers. Money is stored as integer micros (1 unit = 1_000_000 micros)."""

from __future__ import annotations

import math
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

MICROS_PER_UNIT = 1_000_000


def to_micros(value: Decimal | str | int | float) -> int:
    """Convert a money amount in main units to integer micros (half-even rounding).

    Floats go through ``Decimal(str(x))`` so ``0.1`` means exactly 0.1.
    """
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return int((amount * MICROS_PER_UNIT).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def from_micros(micros: int) -> Decimal:
    """Convert integer micros to a normalised Decimal in main units (``12_500_000`` -> ``12.5``)."""
    amount = Decimal(micros).scaleb(-6).normalize()
    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent > 0:
        return amount.quantize(Decimal(1))
    return amount


# ISO 4217 minor units. Every other currency has two decimals.
_ZERO_DECIMAL = frozenset(
    {
        "BIF",
        "CLP",
        "DJF",
        "GNF",
        "ISK",
        "JPY",
        "KMF",
        "KRW",
        "PYG",
        "RWF",
        "UGX",
        "UYI",
        "VND",
        "VUV",
        "XAF",
        "XOF",
        "XPF",
    }  # fmt: skip
)
_THREE_DECIMAL = frozenset({"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"})


def minor_unit_digits(currency: str) -> int:
    """Decimals in the currency's minor unit: 2 for INR, 0 for JPY, 3 for KWD."""
    code = currency.upper()
    if code in _ZERO_DECIMAL:
        return 0
    return 3 if code in _THREE_DECIMAL else 2


def round_money(value: float | Decimal, currency: str) -> float:
    """A money amount in main units rounded to the currency's minor unit, for API responses.

    Sums and differences of floats pick up noise (`-18631.460000000006`); rounding at the edge
    removes it. Half-up, like `format_money`, so the number and its display always agree.
    """
    if isinstance(value, float) and not math.isfinite(value):
        return value
    exponent = Decimal(1).scaleb(-minor_unit_digits(currency))
    rounded = Decimal(str(value)).quantize(exponent, rounding=ROUND_HALF_UP)
    return float(rounded) + 0.0  # + 0.0 turns -0.0 into 0.0
