"""Default detection threshold 3.0 -> 3.5 (D24)

The evaluation (docs/evaluation/evaluation-report.md) showed that, with CPA and CVR as evidence
only (D26), threshold 3.0 gave 1.8 false alarms per campaign-month on the hold-out datasets and
threshold 3.5 gave 0.7. New accounts get 3.5. Accounts whose threshold was never changed by a
user (still 3.0 and no `threshold` row in `settings_history`) move to the new default; every
threshold a user chose or changed is left alone.

Revision ID: 20270310_0007_detection_defaults
Revises: 20270301_0006_job_type_retention
"""

from __future__ import annotations

from alembic import op

revision = "20270310_0007_detection_defaults"
down_revision = "20270301_0006_job_type_retention"
branch_labels = None
depends_on = None

_UNTOUCHED = (
    "NOT EXISTS (SELECT 1 FROM settings_history h "
    "WHERE h.account_id = detection_settings.account_id AND h.field = 'threshold')"
)


def upgrade() -> None:
    op.execute("ALTER TABLE detection_settings ALTER COLUMN threshold SET DEFAULT 3.5")
    op.execute(
        f"UPDATE detection_settings SET threshold = 3.5 WHERE threshold = 3.0 AND {_UNTOUCHED}"
    )


def downgrade() -> None:
    """Restore the old default and move accounts that still have the new default back.

    An account whose threshold was never changed by a user and still reads 3.5 cannot be told
    apart from one that was set to 3.5 by hand without a history row, which a user cannot do
    (every change writes history), so reverting those rows is safe.
    """
    op.execute("ALTER TABLE detection_settings ALTER COLUMN threshold SET DEFAULT 3.0")
    op.execute(
        f"UPDATE detection_settings SET threshold = 3.0 WHERE threshold = 3.5 AND {_UNTOUCHED}"
    )
