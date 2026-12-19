"""Inputs and output of the alert renderer (pure data, alert-message-spec §9)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class AnomalyView:
    metric: str  # cost | clicks | impressions | ctr | cpc | conversions | cvr | cpa
    direction: str  # spike | drop
    rule: str  # zscore | mad | zero_conversion
    method: str  # zscore | mad
    observed: float
    baseline: float
    spread_effective: float
    z_score: float
    ratio: float | None
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int
    severity: str  # info | warning | critical
    clicks_on_day: float | None = None  # needed by the zero-conversion headline


@dataclass(frozen=True)
class Links:
    alert_url: str
    campaign_url: str
    mute_url: str
    settings_url: str


@dataclass(frozen=True)
class RenderContext:
    account_name: str
    currency_code: str
    campaign_name: str
    metric_date: date
    anomalies: tuple[AnomalyView, ...]
    links: Links
    persistent_days: int = 0  # >= 2 adds " This has continued for N days."
    update: bool = False  # severity increased -> "Update: " subject prefix


@dataclass(frozen=True)
class RenderedAlert:
    severity: str
    headline: str
    what_to_check: str
    other_lines: tuple[str, ...]
    details: str
    email_subject: str
    email_text: str
    email_html: str
