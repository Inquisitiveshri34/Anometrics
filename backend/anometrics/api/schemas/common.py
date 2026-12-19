"""Models shared by several endpoints."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    """Base class for request bodies: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class OpenAlerts(BaseModel):
    critical: int
    warning: int
    info: int


class DateRange(BaseModel):
    """Inclusive date range; `from` is a Python keyword, so the field is aliased."""

    model_config = ConfigDict(populate_by_name=True)

    from_: date = Field(alias="from")
    to: date
