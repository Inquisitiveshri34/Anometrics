"""SQL for the calculated-metrics view (database-design §4)."""

from __future__ import annotations

V_CAMPAIGN_DAILY_SQL = """
CREATE VIEW v_campaign_daily AS
SELECT
  d.campaign_id,
  c.account_id,
  d.metric_date,
  d.impressions,
  d.clicks,
  d.cost_micros,
  d.cost_micros / 1e6                                         AS cost,
  d.conversions,
  d.conversion_value_micros / 1e6                             AS conversion_value,
  d.is_filled,
  d.clicks::numeric        / NULLIF(d.impressions, 0)         AS ctr,
  (d.cost_micros / 1e6)    / NULLIF(d.clicks, 0)              AS cpc,
  d.conversions            / NULLIF(d.clicks, 0)              AS cvr,
  (d.cost_micros / 1e6)    / NULLIF(d.conversions, 0)         AS cpa,
  (d.conversion_value_micros::numeric) / NULLIF(d.cost_micros, 0) AS roas
FROM daily_metrics d
JOIN campaigns c ON c.id = d.campaign_id
"""

DROP_V_CAMPAIGN_DAILY_SQL = "DROP VIEW IF EXISTS v_campaign_daily"
