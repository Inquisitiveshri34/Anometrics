"""`render_alert`: the full wording of one alert, for the app and for email (spec §5–§8)."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from anometrics.alerts.grouping import METRIC_PRIORITY, SEVERITY_RANK
from anometrics.alerts.templates.context import AnomalyView, RenderContext, RenderedAlert
from anometrics.alerts.templates.details import details_line
from anometrics.alerts.templates.hints import what_to_check
from anometrics.alerts.templates.phrases import (
    METRIC_LABELS,
    change_phrase,
    format_value,
)
from anometrics.alerts.templates.subjects import email_subject
from anometrics.core.formatting import format_count, format_date
from anometrics.detect.types import Metric, Severity

_TEMPLATE_DIR = Path(__file__).parent
_PRIORITY = {metric.value: rank for rank, metric in enumerate(METRIC_PRIORITY)}

# Every sentence exists twice: the headline form (names the campaign and the date) and the short
# form used for the other changes of a grouped alert. `{obs}` and `{base}` are formatted values,
# `{phrase}` the change phrase of spec §4.1.
_HEAD: dict[tuple[str, str], str] = {
    ("cost", "spike"): "Spend is {phrase} for {campaign} ({obs} vs {base}) on {date}.",
    ("cost", "drop"): "Spend fell to {obs} for {campaign} on {date}, {phrase} ({base}).",
    ("clicks", "spike"): "Clicks are {phrase} for {campaign} ({obs} vs {base}) on {date}.",
    ("clicks", "drop"): "Clicks fell to {obs} for {campaign} on {date}, {phrase} ({base}).",
    ("impressions", "spike"): (
        "Your ads were shown {phrase} for {campaign} ({obs} vs {base} impressions) on {date}."
    ),
    ("impressions", "drop"): (
        "Your ads were shown much less than usual for {campaign} on {date}: "
        "{obs} impressions, {phrase} ({base})."
    ),
    ("ctr", "drop"): (
        "Fewer people clicked your ads for {campaign} on {date}: "
        "click-through rate fell to {obs} from a usual {base}."
    ),
    ("ctr", "spike"): (
        "More people than usual clicked your ads for {campaign} on {date}: "
        "click-through rate rose to {obs} from a usual {base}."
    ),
    ("cpc", "spike"): (
        "Each click cost more than usual for {campaign} on {date}: "
        "cost per click rose to {obs} from a usual {base}."
    ),
    ("cpc", "drop"): (
        "Clicks were cheaper than usual for {campaign} on {date}: "
        "cost per click fell to {obs} from a usual {base}."
    ),
    (
        "conversions",
        "drop",
    ): "Conversions fell to {obs} for {campaign} on {date}, {phrase} ({base}).",
    (
        "conversions",
        "spike",
    ): "Conversions were {phrase} for {campaign} on {date} ({obs} vs {base}).",
    ("cvr", "drop"): (
        "Fewer clicks turned into conversions for {campaign} on {date}: "
        "conversion rate fell to {obs} from a usual {base}."
    ),
    ("cvr", "spike"): (
        "More clicks than usual turned into conversions for {campaign} on {date}: "
        "conversion rate rose to {obs} from a usual {base}."
    ),
    ("cpa", "spike"): (
        "Each conversion cost more than usual for {campaign} on {date}: "
        "cost per conversion rose to {obs} from a usual {base}."
    ),
    ("cpa", "drop"): (
        "Each conversion cost less than usual for {campaign} on {date}: "
        "cost per conversion fell to {obs} from a usual {base}."
    ),
}

_OTHER: dict[tuple[str, str], str] = {
    ("cost", "spike"): "Spend was {phrase} ({obs} vs {base}).",
    ("cost", "drop"): "Spend fell to {obs}, {phrase} ({base}).",
    ("clicks", "spike"): "Clicks were {phrase} ({obs} vs {base}).",
    ("clicks", "drop"): "Clicks fell to {obs}, {phrase} ({base}).",
    ("impressions", "spike"): "Your ads were shown {phrase} ({obs} vs {base} impressions).",
    ("impressions", "drop"): (
        "Your ads were shown much less than usual: {obs} impressions, {phrase} ({base})."
    ),
    ("ctr", "drop"): (
        "Fewer people clicked your ads: click-through rate fell to {obs} from a usual {base}."
    ),
    ("ctr", "spike"): (
        "More people than usual clicked your ads: "
        "click-through rate rose to {obs} from a usual {base}."
    ),
    ("cpc", "spike"): (
        "Each click cost more than usual: cost per click rose to {obs} from a usual {base}."
    ),
    ("cpc", "drop"): (
        "Clicks were cheaper than usual: cost per click fell to {obs} from a usual {base}."
    ),
    ("conversions", "drop"): "Conversions fell to {obs}, {phrase} ({base}).",
    ("conversions", "spike"): "Conversions were {phrase} ({obs} vs {base}).",
    ("cvr", "drop"): (
        "Fewer clicks turned into conversions: conversion rate fell to {obs} from a usual {base}."
    ),
    ("cvr", "spike"): (
        "More clicks than usual turned into conversions: "
        "conversion rate rose to {obs} from a usual {base}."
    ),
    ("cpa", "spike"): (
        "Each conversion cost more than usual: "
        "cost per conversion rose to {obs} from a usual {base}."
    ),
    ("cpa", "drop"): (
        "Each conversion cost less than usual: "
        "cost per conversion fell to {obs} from a usual {base}."
    ),
}

_SEVERITY_ICON = {"critical": "▲", "warning": "●", "info": "◆"}


def _sort_key(anomaly: AnomalyView) -> tuple[int, int]:
    return (-SEVERITY_RANK[Severity(anomaly.severity)], _PRIORITY[Metric(anomaly.metric).value])


def _zero_conversion(anomaly: AnomalyView, *, campaign: str | None, date_text: str | None) -> str:
    usual = format_count(anomaly.baseline)
    where = "" if campaign is None else f" for {campaign} on {date_text}"
    if anomaly.clicks_on_day is not None:
        got = f", although it got {format_count(anomaly.clicks_on_day)} clicks"
        tail = f" (it usually gets about {usual} conversions a day)."
    else:
        got = ""
        tail = f" (it usually gets about {usual} conversions a day)."
    tracking = " This may be a tracking problem." if campaign is not None else ""
    return f"No conversions were recorded{where}{got}{tail}{tracking}"


def _sentence(
    anomaly: AnomalyView, currency: str, *, campaign: str | None = None, date_text: str = ""
) -> str:
    """The headline sentence (with `campaign`) or the short sentence for a grouped alert."""
    if anomaly.rule == "zero_conversion":
        return _zero_conversion(anomaly, campaign=campaign, date_text=date_text)
    key = (anomaly.metric, anomaly.direction)
    template = (_OTHER if campaign is None else _HEAD)[key]
    observed = format_value(anomaly.metric, anomaly.observed, currency)
    if anomaly.observed == 0 and anomaly.metric not in ("ctr", "cpc", "cvr", "cpa"):
        observed = "zero"
    return template.format(
        campaign=campaign,
        date=date_text,
        obs=observed,
        base=format_value(anomaly.metric, anomaly.baseline, currency),
        phrase=change_phrase(anomaly),
    )


_text_env = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=False,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)  # plain text must not be HTML-escaped
_html_env = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=True,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_alert(ctx: RenderContext) -> RenderedAlert:
    """Render one alert. The most severe anomaly leads; the others become `other_lines`."""
    if not ctx.anomalies:
        raise ValueError("an alert needs at least one anomaly")
    ordered = sorted(ctx.anomalies, key=_sort_key)
    lead, others = ordered[0], ordered[1:]
    date_text = format_date(ctx.metric_date)

    headline = _sentence(lead, ctx.currency_code, campaign=ctx.campaign_name, date_text=date_text)
    if ctx.persistent_days >= 2:
        headline += f" This has continued for {ctx.persistent_days} days."
    hint = what_to_check(lead)
    other_lines = tuple(_sentence(a, ctx.currency_code) for a in others)
    details = details_line(lead, ctx.currency_code)
    severity = lead.severity
    subject = email_subject(severity, ctx.campaign_name, lead, ctx.currency_code, update=ctx.update)

    page = {
        "subject": subject,
        "severity": severity,
        "severity_label": severity.capitalize(),
        "severity_icon": _SEVERITY_ICON[severity],
        "account": ctx.account_name,
        "campaign": ctx.campaign_name,
        "headline": headline,
        "what_to_check": hint,
        "other_lines": other_lines,
        "details": details,
        "links": ctx.links,
        "update": ctx.update,
        "lead_label": METRIC_LABELS[lead.metric],
    }
    return RenderedAlert(
        severity=severity,
        headline=headline,
        what_to_check=hint,
        other_lines=other_lines,
        details=details,
        email_subject=subject,
        email_text=_text_env.get_template("email.txt.j2").render(page),
        email_html=_html_env.get_template("email.html.j2").render(page),
    )
