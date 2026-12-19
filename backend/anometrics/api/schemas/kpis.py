"""KPI card responses (api-design §6.3)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel

from anometrics.api.schemas.common import DateRange


class KpiOut(BaseModel):
    key: Literal["cost", "clicks", "conversions", "cpa", "ctr"]
    label: str
    value: float | None
    value_display: str
    previous: float | None
    change_abs: float | None
    change_pct: float | None
    change_display: str
    direction: Literal["up", "down", "flat"]
    is_good: bool


class KpisOut(BaseModel):
    account_id: uuid.UUID
    period: DateRange
    previous_period: DateRange
    kpis: list[KpiOut]
