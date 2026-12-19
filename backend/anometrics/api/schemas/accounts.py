"""Account responses (api-design §6.3)."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel

from anometrics.api.schemas.common import OpenAlerts


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    source: str
    currency_code: str
    time_zone: str
    open_alerts: OpenAlerts
    last_data_date: date | None
