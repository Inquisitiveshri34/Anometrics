"""Money helpers. Money is stored as integer micros (1 unit = 1_000_000 micros)."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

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
