"""Allow job_type 'retention' in job_runs

Revision ID: 20270301_0006_job_type_retention
Revises: 20270115_0005_alerts
"""

from __future__ import annotations

import sqlalchemy as sa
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
    """Remove the retention run records first, then restore the narrower CHECK.

    The old constraint cannot hold a 'retention' row, so those rows (history of past retention
    runs, nothing else refers to them) are deleted before it is re-added. Both steps run in the
    migration's transaction: if anything fails, nothing is changed.
    """
    removed = (
        op.get_bind().execute(sa.text("DELETE FROM job_runs WHERE job_type = 'retention'")).rowcount
    )
    print(f"downgrade: deleted {removed} 'retention' row(s) from job_runs")  # noqa: T201
    _set(_OLD)
