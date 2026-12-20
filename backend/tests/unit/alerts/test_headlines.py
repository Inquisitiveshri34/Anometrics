"""`headlines.headline` is a thin wrapper over `render_alert`."""

from __future__ import annotations

from datetime import date

from anometrics.alerts.templates.context import AnomalyView, Links, RenderContext
from anometrics.alerts.templates.headlines import format_date, headline
from anometrics.alerts.templates.render import render_alert

LINKS = Links(
    "http://a/alerts/1", "http://a/campaigns/1", "http://a/campaigns/1?mute=1", "http://a/s"
)


def _context() -> RenderContext:
    anomaly = AnomalyView(
        metric="cost", direction="spike", rule="zscore", method="zscore", observed=13580.0,
        baseline=3880.0, spread_effective=400.0, z_score=9.0, ratio=3.5, threshold=3.0,
        window_start=date(2025, 12, 22), window_end=date(2026, 1, 4), baseline_days=14,
        severity="critical",
    )  # fmt: skip
    return RenderContext("Shop", "INR", "Campaign X", date(2026, 1, 5), (anomaly,), LINKS)


def test_date_format() -> None:
    assert format_date(date(2026, 1, 5)) == "5 Jan 2026"
    assert format_date(date(2026, 12, 16)) == "16 Dec 2026"


def test_headline_is_the_rendered_headline() -> None:
    context = _context()
    assert headline(context) == render_alert(context).headline
    assert headline(context).startswith("Spend is 3.5× the 14-day average for Campaign X")
