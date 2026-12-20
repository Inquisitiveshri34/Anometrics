"""PR-20 acceptance tests: exact alert wording from docs/detection/alert-message-spec.md."""
from __future__ import annotations

from datetime import date

import pytest

from anometrics.alerts.templates.context import AnomalyView, Links, RenderContext
from anometrics.alerts.templates.render import render_alert

DAY = date(2026, 12, 16)
LINKS = Links(alert_url="http://localhost:4200/alerts/abc", campaign_url="http://localhost:4200/campaigns/c1",
              mute_url="http://localhost:4200/campaigns/c1?mute=1", settings_url="http://localhost:4200/settings")


def view(metric="cost", direction="spike", observed=12_400.0, baseline=3_880.0, severity="critical",
         rule="zscore", method="zscore", z=20.3, spread=420.0, clicks_on_day=None):
    ratio = observed / baseline if baseline else None
    return AnomalyView(metric=metric, direction=direction, rule=rule, method=method, observed=observed,
                       baseline=baseline, spread_effective=spread, z_score=z, ratio=ratio, threshold=3.0,
                       window_start=date(2026, 12, 2), window_end=date(2026, 12, 15), baseline_days=14,
                       severity=severity, clicks_on_day=clicks_on_day)


def ctx(*anomalies, campaign="Campaign X", **kwargs):
    return RenderContext(account_name="Décor Store", currency_code="INR", campaign_name=campaign,
                         metric_date=DAY, anomalies=tuple(anomalies), links=LINKS, **kwargs)


def test_spend_spike_headline_and_subject():
    r = render_alert(ctx(view()))
    assert r.headline == "Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880) on 16 Dec 2026."
    assert r.email_subject == "[Critical] Campaign X: spend 3.2× normal"
    assert r.severity == "critical"
    assert "z-score" not in r.headline
    assert r.what_to_check == ("Check recent budget or bid changes, new keywords or audiences, "
                               "and whether the campaign's daily budget was edited.")


def test_spend_drop():
    r = render_alert(ctx(view(direction="drop", observed=420.0, z=-8.2)))
    assert r.headline == "Spend fell to ₹420 for Campaign X on 16 Dec 2026, 89% below the 14-day average (₹3,880)."
    assert r.email_subject == "[Critical] Campaign X: spend 89% below normal"


def test_small_increase_uses_percent():
    r = render_alert(ctx(view(observed=3_880.0 * 1.38, z=4.1, severity="warning")))
    assert r.headline.startswith("Spend is 38% above the 14-day average for Campaign X")


def test_mad_method_wording():
    r = render_alert(ctx(view(method="mad", rule="mad")))
    assert "3.2× the usual level over the last 14 days" in r.headline


def test_zero_conversion_headline():
    r = render_alert(ctx(view(metric="conversions", direction="drop", rule="zero_conversion", observed=0.0,
                              baseline=12.0, z=-9.0, spread=1.5, clicks_on_day=380.0)))
    assert r.headline == ("No conversions were recorded for Campaign X on 16 Dec 2026, although it got 380 clicks "
                          "(it usually gets about 12 conversions a day). This may be a tracking problem.")
    assert r.email_subject == "[Critical] Campaign X: no conversions recorded"


def test_cost_per_click_rise():
    r = render_alert(ctx(view(metric="cpc", observed=14.76, baseline=9.70, severity="warning", z=5.1, spread=0.9)))
    assert r.headline == ("Each click cost more than usual for Campaign X on 16 Dec 2026: "
                          "cost per click rose to ₹14.76 from a usual ₹9.70.")
    assert r.email_subject == "[Warning] Campaign X: cost per click up to ₹14.76"


def test_click_through_rate_drop():
    r = render_alert(ctx(view(metric="ctr", direction="drop", observed=0.012, baseline=0.034,
                              severity="warning", z=-4.4, spread=0.005)))
    assert r.headline == ("Fewer people clicked your ads for Campaign X on 16 Dec 2026: "
                          "click-through rate fell to 1.2% from a usual 3.4%.")


def test_clicks_spike():
    r = render_alert(ctx(view(metric="clicks", observed=840.0, baseline=400.0, severity="warning", z=5.0, spread=40.0)))
    assert r.headline == "Clicks are 2.1× the 14-day average for Campaign X (840 vs 400) on 16 Dec 2026."


def test_grouped_alert_uses_most_severe_headline_and_lists_others():
    r = render_alert(ctx(
        view(metric="clicks", observed=840.0, baseline=400.0, severity="warning", z=5.0, spread=40.0),
        view(),
        view(metric="cpc", observed=14.76, baseline=9.70, severity="warning", z=5.1, spread=0.9),
    ))
    assert r.headline.startswith("Spend is 3.2×")
    assert len(r.other_lines) == 2
    assert "2.1×" in r.other_lines[0] and "840 vs 400" in r.other_lines[0]
    assert "₹14.76" in r.other_lines[1]


def test_details_line():
    r = render_alert(ctx(view()))
    for part in ("14 days", "2–15 Dec 2026", "₹3,880", "₹420", "z-score 20.3", "alerts start at 3.0"):
        assert part in r.details, part


def test_persistent_change_suffix():
    r = render_alert(ctx(view(), persistent_days=3))
    assert r.headline.endswith("This has continued for 3 days.")


def test_update_subject_prefix():
    assert render_alert(ctx(view(), update=True)).email_subject == "Update: [Critical] Campaign X: spend 3.2× normal"


def test_info_alert_subject():
    r = render_alert(ctx(view(metric="conversions", observed=30.0, baseline=12.0, severity="info", z=6.5, spread=2.0)))
    assert r.severity == "info" and r.email_subject.startswith("[Info] ")


def test_long_campaign_names_are_truncated_in_subjects():
    name = "Search - " + "Very Long Campaign Name " * 4
    r = render_alert(ctx(view(), campaign=name))
    campaign_part = r.email_subject.removeprefix("[Critical] ").split(": spend")[0]
    assert len(campaign_part) <= 60 and campaign_part.endswith("…")
    assert name in r.email_text


def test_email_bodies_are_complete():
    r = render_alert(ctx(view()))
    for part in ("Décor Store", "Campaign X", r.headline, "What to check", LINKS.alert_url, "Details"):
        assert part in r.email_text, part
    assert 'lang="en"' in r.email_html and LINKS.alert_url in r.email_html


def test_html_escapes_campaign_names():
    r = render_alert(ctx(view(), campaign="<script>alert(1)</script>"))
    assert "&lt;script&gt;" in r.email_html
    assert "<script>alert(1)</script>" not in r.email_html


@pytest.mark.parametrize("metric", ["cost", "clicks", "impressions", "ctr", "cpc", "conversions", "cvr", "cpa"])
@pytest.mark.parametrize("direction", ["spike", "drop"])
def test_every_metric_and_direction_renders_completely(metric, direction):
    observed, baseline = (30.0, 10.0) if direction == "spike" else (2.0, 10.0)
    if metric in ("ctr", "cvr"):
        observed, baseline = observed / 1000, baseline / 1000
    r = render_alert(ctx(view(metric=metric, direction=direction, observed=observed, baseline=baseline,
                              severity="warning", z=5.0 if direction == "spike" else -5.0, spread=1.0)))
    assert "Campaign X" in r.headline and "16 Dec 2026" in r.headline
    assert r.what_to_check and r.details and r.email_subject
    assert len(r.headline) <= 200
