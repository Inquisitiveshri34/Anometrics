"""job_runs and the daily_metrics.last_run_id foreign key

Revision ID: 20270101_0004_job_runs
Revises: 20270101_0003_campaigns_metrics
"""

from __future__ import annotations

from alembic import op

revision = "20270101_0004_job_runs"
down_revision = "20270101_0003_campaigns_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE job_runs (
          id uuid NOT NULL DEFAULT gen_random_uuid(),
          parent_run_id uuid,
          job_type text NOT NULL,
          trigger text NOT NULL DEFAULT 'manual',
          source text,
          account_id uuid,
          range_start date,
          range_end date,
          status text NOT NULL,
          started_at timestamptz NOT NULL,
          finished_at timestamptz,
          rows_read integer NOT NULL DEFAULT 0,
          rows_upserted integer NOT NULL DEFAULT 0,
          rows_filled integer NOT NULL DEFAULT 0,
          anomalies_created integer NOT NULL DEFAULT 0,
          anomalies_retracted integer NOT NULL DEFAULT 0,
          alerts_created integer NOT NULL DEFAULT 0,
          notifications_sent integer NOT NULL DEFAULT 0,
          notifications_failed integer NOT NULL DEFAULT 0,
          error_code text,
          error_message text,
          details jsonb,
          CONSTRAINT ck_job_runs_job_type CHECK (
            job_type IN ('pipeline','ingest','detect','notify','backfill','evaluate')),
          CONSTRAINT ck_job_runs_trigger CHECK (trigger IN ('schedule','manual','api')),
          CONSTRAINT ck_job_runs_status CHECK (
            status IN ('running','succeeded','partial','failed','skipped_locked')),
          CONSTRAINT pk_job_runs PRIMARY KEY (id),
          CONSTRAINT fk_job_runs_parent_run_id_job_runs
            FOREIGN KEY (parent_run_id) REFERENCES job_runs(id) ON DELETE CASCADE,
          CONSTRAINT fk_job_runs_account_id_accounts
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE SET NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_job_runs_job_type_started_at ON job_runs (job_type, started_at DESC)"
    )
    op.execute(
        "CREATE INDEX ix_job_runs_account_id_started_at ON job_runs (account_id, started_at DESC)"
    )
    op.execute(
        "ALTER TABLE daily_metrics ADD CONSTRAINT fk_daily_metrics_last_run_id_job_runs "
        "FOREIGN KEY (last_run_id) REFERENCES job_runs(id) ON DELETE SET NULL"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE daily_metrics DROP CONSTRAINT fk_daily_metrics_last_run_id_job_runs")
    op.execute("DROP TABLE job_runs")
