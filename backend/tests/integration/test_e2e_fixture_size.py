"""The E2E seed fails loudly when it has too few open critical alerts for the suite."""

from __future__ import annotations

import pytest

from anometrics.core.errors import AnometricsError
from anometrics.demo import E2E_MIN_OPEN_CRITICAL, check_e2e_critical_alerts

pytestmark = pytest.mark.integration


def test_check_fails_with_the_numbers_when_too_few(db, sql):
    sql("DELETE FROM alerts")
    with pytest.raises(AnometricsError) as error:
        check_e2e_critical_alerts(db)
    message = str(error.value)
    assert "0 open critical alerts" in message and f"at least {E2E_MIN_OPEN_CRITICAL}" in message


def test_minimum_is_repeats_times_use_plus_one():
    assert E2E_MIN_OPEN_CRITICAL == 7
