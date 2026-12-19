"""The minimal headline names the campaign, the date and both numbers."""

from __future__ import annotations

from datetime import date

from anometrics.alerts.templates.headlines import WHAT_TO_CHECK, format_date, headline
from anometrics.detect.types import Direction, Metric, Rule

DAY = date(2026, 1, 5)


def _headline(**overrides: object) -> str:
    args: dict[str, object] = {
        "metric": Metric.COST,
        "direction": Direction.SPIKE,
        "rule": Rule.ZSCORE,
        "observed": 13580.0,
        "baseline": 3880.0,
        "ratio": 3.5,
        "campaign_name": "Campaign X",
        "metric_date": DAY,
    }
    args.update(overrides)
    return headline(**args)  # type: ignore[arg-type]


def test_date_format() -> None:
    assert format_date(DAY) == "5 Jan 2026"
    assert format_date(date(2026, 12, 16)) == "16 Dec 2026"


def test_spike_names_campaign_date_and_multiple() -> None:
    text = _headline()
    assert "Campaign X" in text and "5 Jan 2026" in text
    assert text.startswith("Spend is 3.5× the usual level")
    assert "13,580 vs 3,880" in text


def test_spike_without_a_ratio_still_reads_well() -> None:
    assert "unusually high" in _headline(ratio=None, metric=Metric.CPA)


def test_drop_says_fell_to_with_both_numbers() -> None:
    text = _headline(direction=Direction.DROP, metric=Metric.CLICKS, observed=20.0, baseline=400.0)
    assert text.startswith("Clicks fell to 20 from a usual 400")
    assert "Campaign X" in text and "5 Jan 2026" in text


def test_small_numbers_keep_their_precision() -> None:
    text = _headline(metric=Metric.CTR, observed=0.0123, baseline=0.04, ratio=0.3,
                     direction=Direction.DROP)  # fmt: skip
    assert "0.0123" in text and "0.04" in text


def test_zero_conversion_rule_has_its_own_wording() -> None:
    text = _headline(
        metric=Metric.CONVERSIONS, direction=Direction.DROP, rule=Rule.ZERO_CONVERSION,
        observed=0.0, baseline=12.0, ratio=0.0,
    )  # fmt: skip
    assert text.startswith("No conversions were recorded for Campaign X on 5 Jan 2026")


def test_what_to_check_placeholder() -> None:
    assert WHAT_TO_CHECK == "See the alert details."
