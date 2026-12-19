"""Daily metrics (facts only; ratios come from the v_campaign_daily view)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from anometrics.db.base import Base


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    __table_args__ = (
        CheckConstraint("impressions >= 0", name="impressions_nonneg"),
        CheckConstraint("clicks >= 0", name="clicks_nonneg"),
        CheckConstraint("cost_micros >= 0", name="cost_micros_nonneg"),
        CheckConstraint("conversions >= 0", name="conversions_nonneg"),
        CheckConstraint("conversion_value_micros >= 0", name="conversion_value_micros_nonneg"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="RESTRICT"), primary_key=True
    )
    metric_date: Mapped[date] = mapped_column(Date, primary_key=True)
    impressions: Mapped[int] = mapped_column(BigInteger, nullable=False)
    clicks: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cost_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    conversions: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    conversion_value_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_filled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_runs.id", ondelete="SET NULL")
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
