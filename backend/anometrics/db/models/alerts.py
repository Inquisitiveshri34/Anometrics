"""Anomalies, alerts, alert events, notifications and mutes (database-design §3.10–3.14)."""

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
    Identity,
    Index,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from anometrics.db.base import Base, CreatedAtMixin, TimestampMixin

_SEVERITIES = "('info','warning','critical')"
_METRICS = "('cost','clicks','impressions','ctr','cpc','conversions','cvr','cpa')"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(f"severity IN {_SEVERITIES}", name="severity"),
        CheckConstraint(
            "status IN ('open','acknowledged','dismissed','false_positive','retracted')",
            name="status",
        ),
        UniqueConstraint("campaign_id", "metric_date", name="uq_alerts_campaign_id"),
        Index(
            "ix_alerts_account_id_status_metric_date",
            "account_id",
            "status",
            text("metric_date DESC"),
        ),
        Index(
            "ix_alerts_account_id_severity_metric_date",
            "account_id",
            "severity",
            text("metric_date DESC"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    headline_metric: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str] = mapped_column(Text, nullable=False)
    what_to_check: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'"))
    status_note: Mapped[str | None] = mapped_column(Text)
    status_changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_muted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class Anomaly(TimestampMixin, Base):
    __tablename__ = "anomalies"
    __table_args__ = (
        CheckConstraint(f"metric IN {_METRICS}", name="metric"),
        CheckConstraint("direction IN ('spike','drop')", name="direction"),
        CheckConstraint("rule IN ('zscore','mad','zero_conversion')", name="rule"),
        CheckConstraint("method IN ('zscore','mad')", name="method"),
        CheckConstraint(f"severity IN {_SEVERITIES}", name="severity"),
        CheckConstraint("status IN ('active','retracted')", name="status"),
        UniqueConstraint("campaign_id", "metric_date", "metric", name="uq_anomalies_campaign_id"),
        Index("ix_anomalies_alert_id", "alert_id"),
        Index(
            "ix_anomalies_active_campaign_id_metric_date",
            "campaign_id",
            "metric",
            "metric_date",
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    metric: Mapped[str] = mapped_column(Text, nullable=False)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    observed: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    baseline: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    spread: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    spread_effective: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    z_score: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    ratio: Mapped[Decimal | None] = mapped_column(Numeric)
    threshold: Mapped[Decimal] = mapped_column(Numeric(3, 1), nullable=False)
    window_start: Mapped[date] = mapped_column(Date, nullable=False)
    window_end: Mapped[date] = mapped_column(Date, nullable=False)
    baseline_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alerts.id", ondelete="SET NULL")
    )
    detect_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_runs.id", ondelete="SET NULL")
    )


class AlertEvent(CreatedAtMixin, Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created','anomaly_added','severity_increased','status_changed',"
            "'retracted','muted')",
            name="event_type",
        ),
        Index("ix_alert_events_alert_id", "alert_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    alert_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    from_value: Mapped[str | None] = mapped_column(Text)
    to_value: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(Text)


class Notification(CreatedAtMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("channel IN ('in_app','email')", name="channel"),
        CheckConstraint(f"alert_severity IN {_SEVERITIES}", name="alert_severity"),
        CheckConstraint("status IN ('pending','sent','failed','skipped_muted')", name="status"),
        UniqueConstraint(
            "alert_id", "channel", "recipient", "alert_severity", name="uq_notifications_alert_id"
        ),
        Index(
            "ix_notifications_unread_user_id",
            "user_id",
            postgresql_where=text("channel = 'in_app' AND read_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    alert_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    channel: Mapped[str] = mapped_column(Text, nullable=False)
    recipient: Mapped[str] = mapped_column(Text, nullable=False)
    alert_severity: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CampaignMute(CreatedAtMixin, Base):
    __tablename__ = "campaign_mutes"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="window"),
        Index("ix_campaign_mutes_campaign_id_ends_at", "campaign_id", "ends_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="RESTRICT"), nullable=False
    )
    muted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
