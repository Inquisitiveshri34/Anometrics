"""Campaign responses (api-design §6.3)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from anometrics.api.schemas.common import OpenAlerts


class CampaignRowOut(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    cost: float
    cost_display: str
    clicks: int
    conversions: float
    cpa: float | None
    cpa_display: str
    open_alerts: OpenAlerts
    muted_until: datetime | None


class CampaignOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    name: str
    status: str
    channel_type: str | None
    first_active_date: date | None
    currency_code: str
    time_zone: str
    open_alerts: OpenAlerts
    muted_until: datetime | None
    muted_mute_id: uuid.UUID | None = None
