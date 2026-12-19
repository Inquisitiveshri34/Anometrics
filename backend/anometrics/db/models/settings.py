"""Per-account detection settings and their change history."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from anometrics.db.base import Base


class DetectionSettings(Base):
    __tablename__ = "detection_settings"
    __table_args__ = (
        CheckConstraint("method IN ('zscore','mad')", name="method"),
        CheckConstraint("window_days BETWEEN 7 AND 56", name="window_days"),
        CheckConstraint("threshold BETWEEN 2.0 AND 5.0", name="threshold"),
        CheckConstraint("min_history_days BETWEEN 5 AND window_days", name="min_history_days"),
        CheckConstraint("lookback_days BETWEEN 1 AND 14", name="lookback_days"),
        CheckConstraint("conversion_lag_days BETWEEN 0 AND 7", name="conversion_lag_days"),
        CheckConstraint("min_impressions_ctr >= 0", name="min_impressions_ctr"),
        CheckConstraint("min_clicks_cpc >= 0", name="min_clicks_cpc"),
        CheckConstraint("min_clicks_cvr >= 0", name="min_clicks_cvr"),
        CheckConstraint("min_conversions >= 0", name="min_conversions"),
        CheckConstraint("min_cost_micros >= 0", name="min_cost_micros"),
        CheckConstraint("zero_conv_min_baseline >= 0", name="zero_conv_min_baseline"),
        CheckConstraint(
            "zero_conv_min_click_share BETWEEN 0 AND 1", name="zero_conv_min_click_share"
        ),
        CheckConstraint(
            "email_min_severity IN ('info','warning','critical')", name="email_min_severity"
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    method: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'zscore'"))
    window_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("14")
    )
    threshold: Mapped[Decimal] = mapped_column(
        Numeric(3, 1), nullable=False, server_default=text("3.0")
    )
    min_history_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("7")
    )
    lookback_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("3")
    )
    conversion_lag_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("2")
    )
    min_impressions_ctr: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("500")
    )
    min_clicks_cpc: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("20"))
    min_clicks_cvr: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("30"))
    min_conversions: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, server_default=text("2")
    )
    min_cost_micros: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("1000000")
    )
    zero_conv_min_baseline: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, server_default=text("3")
    )
    zero_conv_min_click_share: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, server_default=text("0.50")
    )
    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    email_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    email_min_severity: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'warning'")
    )
    email_recipients: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SettingsHistory(Base):
    __tablename__ = "settings_history"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    field: Mapped[str] = mapped_column(Text, nullable=False)
    old_value: Mapped[Any | None] = mapped_column(JSONB)
    new_value: Mapped[Any | None] = mapped_column(JSONB)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
