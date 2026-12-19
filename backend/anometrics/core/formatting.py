"""Display formatting for money, counts, percentages and dates (alert-message-spec §4).

Rounding happens only here, at the edge; stored values stay exact.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

DASH = "—"
MINUS = "\u2212"

_SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "AUD": "A$", "CAD": "C$"}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _quantize(value: float | Decimal, places: int) -> Decimal:
    exponent = Decimal(1).scaleb(-places)
    return Decimal(str(value)).quantize(exponent, rounding=ROUND_HALF_UP)


def _group_standard(digits: str) -> str:
    return f"{int(digits):,}"


def _group_indian(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts: list[str] = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join([*parts, tail])


def _grouped(amount: Decimal, *, indian: bool, places: int) -> str:
    """Absolute value of `amount` with grouping and `places` decimals."""
    text = f"{abs(amount):.{places}f}"
    whole, _, fraction = text.partition(".")
    grouped = _group_indian(whole) if indian else _group_standard(whole)
    return f"{grouped}.{fraction}" if fraction else grouped


def format_money(value: float | Decimal, currency: str) -> str:
    """`₹12,400`, `₹1,24,000`, `₹42.50`, `$3,880`: no decimals from 100 up, two below."""
    amount = _quantize(value, 2)
    places = 2
    if abs(amount) >= 100:
        amount, places = _quantize(value, 0), 0
    symbol = _SYMBOLS.get(currency.upper(), f"{currency.upper()}\u00a0")
    sign = MINUS if amount < 0 else ""
    body = _grouped(amount, indian=currency.upper() == "INR", places=places)
    return f"{sign}{symbol}{body}"


def format_count(value: float | Decimal) -> str:
    """Thousands separators; one decimal only when the number is not whole (`3.5`)."""
    whole = _quantize(value, 0)
    if abs(Decimal(str(value)) - whole) < Decimal("0.05"):
        amount = whole
        places = 0
    else:
        amount = _quantize(value, 1)
        places = 1
    sign = MINUS if amount < 0 else ""
    return f"{sign}{_grouped(amount, indian=False, places=places)}"


def format_percent(ratio: float | Decimal) -> str:
    """A ratio as a percentage: one decimal, two when under 1% (`4.1%`, `0.35%`)."""
    pct = Decimal(str(ratio)) * 100
    places = 2 if abs(pct) < 1 else 1
    return f"{_quantize(pct, places)}%"


def format_change_pct(ratio: float | Decimal) -> str:
    """A signed change with one decimal and a true minus sign (`+51.9%`, `−27.4%`)."""
    pct = _quantize(Decimal(str(ratio)) * 100, 1)
    if pct > 0:
        return f"+{pct}%"
    if pct < 0:
        return f"{MINUS}{abs(pct)}%"
    return "0.0%"


def format_date(d: date) -> str:
    """`16 Dec 2026` (no zero padding, English month abbreviations)."""
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def format_date_range(start: date, end: date) -> str:
    """Compact range: `2–15 Dec 2026`, `28 Nov – 11 Dec 2026`, `28 Dec 2026 – 10 Jan 2027`."""
    if start == end:
        return format_date(start)
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{format_date(end)}"
    if start.year == end.year:
        return f"{start.day} {_MONTHS[start.month - 1]} – {format_date(end)}"
    return f"{format_date(start)} – {format_date(end)}"
