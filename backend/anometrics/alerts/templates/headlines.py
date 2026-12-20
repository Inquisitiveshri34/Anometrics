"""Headline wording for stored alerts: a thin wrapper over `render_alert` (PR-20)."""

from __future__ import annotations

from anometrics.alerts.templates.context import RenderContext
from anometrics.alerts.templates.render import render_alert
from anometrics.core.formatting import format_date

__all__ = ["format_date", "headline"]


def headline(ctx: RenderContext) -> str:
    """The headline of the alert `ctx` describes."""
    return render_alert(ctx).headline
