"""Job run, status and admin job responses (api-design §6.8–§6.9)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

from anometrics.api.schemas.common import StrictRequest
from anometrics.jobs.backfill import MAX_RANGE_DAYS


class JobRunItem(BaseModel):
    id: uuid.UUID
    parent_run_id: uuid.UUID | None
    job_type: str
    trigger: str
    source: str | None
    account_id: uuid.UUID | None
    account_name: str | None
    range_start: date | None
    range_end: date | None
    status: str
    started_at: datetime
    finished_at: datetime | None
    rows_read: int
    rows_upserted: int
    rows_filled: int
    anomalies_created: int
    anomalies_retracted: int
    alerts_created: int
    notifications_sent: int
    notifications_failed: int
    error_code: str | None
    error_message: str | None
    details: dict[str, Any] | None


class JobRunDetail(JobRunItem):
    """A run and every run below it (per-account ingest and detect runs, notify), oldest first."""

    children: list[JobRunItem]


class LatestRunOut(BaseModel):
    id: uuid.UUID
    status: str
    error_code: str | None


class StatusOut(BaseModel):
    data_stale: bool
    reason: Literal["last_run_failed", "no_recent_success"] | None
    message: str | None
    last_success_at: datetime | None
    latest_run: LatestRunOut | None


class PipelineRequest(StrictRequest):
    source: Literal["dataset", "google_ads", "all"]
    manifest: str | None = Field(default=None, description="Dataset manifest path (server side)")

    @model_validator(mode="after")
    def _manifest_for_dataset(self) -> Self:
        if self.source == "dataset" and not self.manifest:
            raise ValueError("manifest is required when source is 'dataset'")
        if self.manifest and Path(self.manifest).suffix not in (".yaml", ".yml"):
            raise ValueError("manifest must be a .yaml file")
        return self


class BackfillRequest(StrictRequest):
    account_id: uuid.UUID
    from_: date = Field(alias="from")
    to: date
    dry_run: bool = False
    notify: bool = False

    @model_validator(mode="after")
    def _range(self) -> Self:
        if self.to < self.from_:
            raise ValueError("to must not be before from")
        if (self.to - self.from_).days + 1 > MAX_RANGE_DAYS:
            raise ValueError(f"a backfill covers at most {MAX_RANGE_DAYS} days")
        return self


class RunAccepted(BaseModel):
    run_id: uuid.UUID
