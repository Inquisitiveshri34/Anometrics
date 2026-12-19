"""Campaign mute bodies (api-design §6.6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from anometrics.api.schemas.common import StrictRequest


class MuteCreate(StrictRequest):
    days: Literal[1, 3, 7, 14]
    reason: str | None = Field(default=None, max_length=500)


class MuteOut(BaseModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None
