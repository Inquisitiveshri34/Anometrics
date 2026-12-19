"""Alert status transitions (pure: no database, no HTTP).

`retracted` is set by the system when detection withdraws every anomaly of an alert; it never
appears in this table, so users cannot reach it through the API.
"""

from __future__ import annotations

ALLOWED: dict[str, set[str]] = {
    "open": {"acknowledged", "dismissed", "false_positive"},
    "acknowledged": {"dismissed", "false_positive"},
}

USER_STATUSES: tuple[str, ...] = ("acknowledged", "dismissed", "false_positive")


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in ALLOWED.get(from_status, set())
