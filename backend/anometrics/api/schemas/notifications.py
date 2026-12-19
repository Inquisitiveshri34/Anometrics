"""In-app notification responses (api-design §6.6)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class NotificationItem(BaseModel):
    id: uuid.UUID
    alert_id: uuid.UUID
    severity: str
    campaign_name: str
    headline: str
    created_at: datetime
    read_at: datetime | None


class UnreadCount(BaseModel):
    count: int
