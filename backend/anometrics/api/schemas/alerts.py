"""Alert responses (api-design §6.5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel


class RefOut(BaseModel):
    id: uuid.UUID
    name: str


class AlertListItem(BaseModel):
    id: uuid.UUID
    account: RefOut
    campaign: RefOut
    metric_date: date
    severity: str
    status: str
    headline: str
    anomaly_count: int
    is_muted: bool
    created_at: datetime


class AnomalyOut(BaseModel):
    metric: str
    direction: str
    rule: str
    method: str
    observed: float
    observed_display: str
    baseline: float
    baseline_display: str
    spread: float
    spread_effective: float
    z_score: float
    ratio: float | None
    threshold: float
    window_start: date
    window_end: date
    baseline_days: int
    severity: str
    status: str


class AlertEventOut(BaseModel):
    type: str
    at: datetime
    user: str | None
    from_value: str | None
    to_value: str | None
    note: str | None


class NotificationOut(BaseModel):
    channel: str
    recipient: str
    status: str
    sent_at: datetime | None


class AlertDetail(AlertListItem):
    what_to_check: str
    anomalies: list[AnomalyOut]
    events: list[AlertEventOut]
    notifications: list[NotificationOut]
