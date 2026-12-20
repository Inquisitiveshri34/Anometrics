"""Allow job_type 'retention' in job_runs

Revision ID: 20270301_0006_job_type_retention
Revises: 20270115_0005_alerts
"""

from __future__ import annotations

from alembic import op

revision = "20270301_0006_job_type_retention"
down_revision = "20270115_0005_alerts"
branch_labels = None
depends_on = None

_OLD = "'pipeline','ingest','detect','notify','backfill','evaluate'"
_NEW = _OLD + ",'retention'"


def _set(types: str) -> None:
    op.execute("ALTER TABLE job_runs DROP CONSTRAINT ck_job_runs_job_type")
    op.execute(
        f"ALTER TABLE job_runs ADD CONSTRAINT ck_job_runs_job_type CHECK (job_type IN ({types}))"
    )


def upgrade() -> None:
    _set(_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM job_runs WHERE job_type = 'retention'")
    _set(_OLD)
