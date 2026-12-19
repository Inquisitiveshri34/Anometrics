"""Detection and alert settings (api-design §6.7) and their change history."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

from anometrics.api.schemas.common import StrictRequest

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_RECIPIENTS = 10


def _fail(message: str) -> PydanticCustomError:
    """A validation error whose message reaches the user unprefixed."""
    return PydanticCustomError("settings_value", message)


class MinVolume(StrictRequest):
    impressions_for_ctr: Annotated[int, Field(ge=0)]
    clicks_for_cpc: Annotated[int, Field(ge=0)]
    clicks_for_cvr: Annotated[int, Field(ge=0)]
    conversions: Annotated[float, Field(ge=0)]
    cost: Annotated[float, Field(ge=0)]


class ZeroConversion(StrictRequest):
    min_baseline: Annotated[float, Field(ge=0)]
    min_click_share: Annotated[float, Field(ge=0, le=1)]


class Channels(StrictRequest):
    in_app: bool
    email: bool
    email_min_severity: Literal["info", "warning", "critical"]
    email_recipients: list[str]

    @field_validator("email_recipients")
    @classmethod
    def _recipients(cls, value: list[str]) -> list[str]:
        if len(value) > _MAX_RECIPIENTS:
            raise _fail(f"Use at most {_MAX_RECIPIENTS} recipients")
        cleaned = [item.strip() for item in value]
        for item in cleaned:
            if not _EMAIL.match(item):
                raise _fail(f"{item} is not a valid email address")
        return list(dict.fromkeys(cleaned))


class SettingsIn(StrictRequest):
    """The full object: PUT replaces every field."""

    method: Literal["zscore", "mad"]
    window_days: Annotated[int, Field(ge=7, le=56)]
    threshold: float
    min_history_days: Annotated[int, Field(ge=5, le=56)]
    lookback_days: Annotated[int, Field(ge=1, le=14)]
    conversion_lag_days: Annotated[int, Field(ge=0, le=7)]
    min_volume: MinVolume
    zero_conversion: ZeroConversion
    channels: Channels

    @field_validator("threshold")
    @classmethod
    def _threshold(cls, value: float) -> float:
        if not 2.0 <= value <= 5.0:
            raise _fail("Threshold must be between 2.0 and 5.0")
        return round(value, 1)

    @field_validator("min_history_days")
    @classmethod
    def _history(cls, value: int, info: ValidationInfo) -> int:
        window: Any = info.data.get("window_days")
        if window is not None and value > window:
            raise _fail("Minimum history cannot be longer than the window")
        return value

    def to_columns(self) -> dict[str, Any]:
        """The values by `detection_settings` column name."""
        body = self
        return {
            "method": body.method,
            "window_days": body.window_days,
            "threshold": body.threshold,
            "min_history_days": body.min_history_days,
            "lookback_days": body.lookback_days,
            "conversion_lag_days": body.conversion_lag_days,
            "min_impressions_ctr": body.min_volume.impressions_for_ctr,
            "min_clicks_cpc": body.min_volume.clicks_for_cpc,
            "min_clicks_cvr": body.min_volume.clicks_for_cvr,
            "min_conversions": body.min_volume.conversions,
            "min_cost_micros": round(body.min_volume.cost * 1_000_000),
            "zero_conv_min_baseline": body.zero_conversion.min_baseline,
            "zero_conv_min_click_share": body.zero_conversion.min_click_share,
            "in_app_enabled": body.channels.in_app,
            "email_enabled": body.channels.email,
            "email_min_severity": body.channels.email_min_severity,
            "email_recipients": body.channels.email_recipients,
        }


class SettingsOut(BaseModel):
    method: str
    window_days: int
    threshold: float
    min_history_days: int
    lookback_days: int
    conversion_lag_days: int
    min_volume: MinVolume
    zero_conversion: ZeroConversion
    channels: Channels
    updated_at: datetime


class SettingsHistoryItem(BaseModel):
    field: str
    old_value: Any
    new_value: Any
    changed_by: str | None
    changed_at: datetime
