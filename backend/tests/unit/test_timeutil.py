from datetime import UTC, date, datetime

import pytest

from anometrics.core.timeutil import date_range, local_today, validate_tz


def test_date_range_is_inclusive():
    assert date_range(date(2026, 1, 1), date(2026, 1, 3)) == [
        date(2026, 1, 1),
        date(2026, 1, 2),
        date(2026, 1, 3),
    ]
    assert date_range(date(2026, 1, 3), date(2026, 1, 1)) == []


def test_validate_tz():
    validate_tz("Asia/Kolkata")
    with pytest.raises(ValueError):
        validate_tz("Mars/Olympus")


def test_local_today_needs_aware_datetime():
    with pytest.raises(ValueError):
        local_today("UTC", datetime(2026, 1, 1))
    assert local_today("UTC", datetime(2026, 1, 1, tzinfo=UTC)) == date(2026, 1, 1)
