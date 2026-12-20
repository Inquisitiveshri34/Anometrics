"""The "What to check" library (alert-message-spec §7). The wording is exact."""

from __future__ import annotations

from anometrics.alerts.templates.context import AnomalyView

INFO_HINT = "No action needed. You may want to find out what worked."

ZERO_CONVERSION_HINT = (
    "Open your website and complete a test conversion; check that the conversion tag fires and "
    "that nothing in a recent site update, consent banner or checkout change blocks it."
)

_HINTS: dict[tuple[str, str], str] = {
    ("cost", "spike"): (
        "Check recent budget or bid changes, new keywords or audiences, "
        "and whether the campaign's daily budget was edited."
    ),
    ("cost", "drop"): (
        "Check whether the campaign was paused, ran out of budget, or has ads disapproved; "
        "also check the account's billing status."
    ),
    ("clicks", "spike"): (
        "Check for new keywords, broader matching or new placements, and look at search terms "
        "or placements for low-quality traffic."
    ),
    ("clicks", "drop"): (
        "Check whether ads are still running, whether bids or budget were lowered, "
        "and whether targeting was narrowed."
    ),
    ("impressions", "spike"): (
        "Check for broader targeting, new audiences or keywords, "
        "and any automatically applied recommendations."
    ),
    (
        "impressions",
        "drop",
    ): "Check ad approval status, budget limits and recent targeting changes.",
    ("ctr", "drop"): (
        "Check whether ads are showing for less relevant searches or placements, "
        "and whether ad text or assets changed."
    ),
    ("cpc", "spike"): (
        "Check bid or bidding-strategy changes and whether competition is higher "
        "(for example, a sale season)."
    ),
    ("conversions", "drop"): (
        "Check that your website's checkout or forms work, and that the conversion tracking tag "
        "still fires after recent site changes."
    ),
    ("cvr", "drop"): (
        "Check the landing page and checkout for errors or slowness, and whether traffic quality "
        "changed (see clicks and click-through rate)."
    ),
    ("cpa", "spike"): (
        "Check whether conversions dropped (tracking or site issue) or costs rose (bids, "
        "competition); the other changes listed in this alert usually show which."
    ),
}

# Warning or critical changes the spec table does not list (for example a click-through-rate
# spike) still get a useful pointer.
FALLBACK_HINT = (
    "Check recent changes to budgets, bids, targeting and ads, and compare the other changes "
    "listed in this alert."
)


def what_to_check(anomaly: AnomalyView) -> str:
    """The hint for the alert's headline anomaly."""
    if anomaly.rule == "zero_conversion":
        return ZERO_CONVERSION_HINT
    if anomaly.severity == "info":
        return INFO_HINT
    return _HINTS.get((anomaly.metric, anomaly.direction), FALLBACK_HINT)
