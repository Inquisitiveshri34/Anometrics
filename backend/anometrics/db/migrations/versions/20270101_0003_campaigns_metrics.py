"""campaigns, daily_metrics, v_campaign_daily

Revision ID: 20270101_0003_campaigns_metrics
Revises: 20270101_0002_accounts_settings
"""

from __future__ import annotations

from alembic import op

from anometrics.db.views import DROP_V_CAMPAIGN_DAILY_SQL, V_CAMPAIGN_DAILY_SQL

revision = "20270101_0003_campaigns_metrics"
down_revision = "20270101_0002_accounts_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE campaigns (
          id uuid NOT NULL DEFAULT gen_random_uuid(),
          account_id uuid NOT NULL,
          external_id text NOT NULL,
          name text NOT NULL,
          status text NOT NULL,
          status_changed_on date,
          channel_type text,
          first_active_date date,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT ck_campaigns_status
            CHECK (status IN ('ENABLED','PAUSED','REMOVED','UNKNOWN')),
          CONSTRAINT uq_campaigns_account_id_external_id UNIQUE (account_id, external_id),
          CONSTRAINT pk_campaigns PRIMARY KEY (id),
          CONSTRAINT fk_campaigns_account_id_accounts
            FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE RESTRICT
        )
        """
    )
    op.execute("CREATE INDEX ix_campaigns_account_id ON campaigns (account_id)")
    # last_run_id is a plain column here; the FK to job_runs is added in revision 0004.
    op.execute(
        """
        CREATE TABLE daily_metrics (
          campaign_id uuid NOT NULL,
          metric_date date NOT NULL,
          impressions bigint NOT NULL,
          clicks bigint NOT NULL,
          cost_micros bigint NOT NULL,
          conversions numeric(14,4) NOT NULL,
          conversion_value_micros bigint NOT NULL,
          is_filled boolean NOT NULL DEFAULT false,
          revision integer NOT NULL DEFAULT 0,
          last_run_id uuid,
          ingested_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT pk_daily_metrics PRIMARY KEY (campaign_id, metric_date),
          CONSTRAINT ck_daily_metrics_impressions_nonneg CHECK (impressions >= 0),
          CONSTRAINT ck_daily_metrics_clicks_nonneg CHECK (clicks >= 0),
          CONSTRAINT ck_daily_metrics_cost_micros_nonneg CHECK (cost_micros >= 0),
          CONSTRAINT ck_daily_metrics_conversions_nonneg CHECK (conversions >= 0),
          CONSTRAINT ck_daily_metrics_conversion_value_micros_nonneg
            CHECK (conversion_value_micros >= 0),
          CONSTRAINT fk_daily_metrics_campaign_id_campaigns
            FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(V_CAMPAIGN_DAILY_SQL)


def downgrade() -> None:
    op.execute(DROP_V_CAMPAIGN_DAILY_SQL)
    op.execute("DROP TABLE daily_metrics")
    op.execute("DROP TABLE campaigns")
