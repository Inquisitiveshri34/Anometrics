"""Campaign series responses (api-design §6.4)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel

from anometrics.detect.types import Direction, Method, Severity


class SeriesSettingsOut(BaseModel):
    method: Method
    window_days: int
    threshold: float


class AnomalyMarkerOut(BaseModel):
    alert_id: uuid.UUID | None
    severity: Severity
    direction: Direction
    z_score: float


class SeriesPointOut(BaseModel):
    date: date
    value: float | None
    is_filled: bool
    baseline: float | None
    band_low: float | None
    band_high: float | None
    anomaly: AnomalyMarkerOut | None


class SeriesOut(BaseModel):
    campaign_id: uuid.UUID
    metric: str
    unit: Literal["currency", "count", "ratio"]
    currency_code: str
    settings: SeriesSettingsOut
    points: list[SeriesPointOut]
