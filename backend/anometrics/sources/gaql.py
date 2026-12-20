"""Google Ads Query Language (GAQL) text. Dates come only from typed `date` objects."""

from __future__ import annotations

from datetime import date

CUSTOMER_QUERY = """
SELECT
  customer.id,
  customer.descriptive_name,
  customer.currency_code,
  customer.time_zone,
  customer.test_account,
  customer.manager
FROM customer
LIMIT 1
""".strip()

CAMPAIGNS_QUERY = """
SELECT
  campaign.id,
  campaign.name,
  campaign.status,
  campaign.advertising_channel_type
FROM campaign
WHERE campaign.status != 'REMOVED'
""".strip()

_DAILY_METRICS = """
SELECT
  campaign.id,
  segments.date,
  metrics.impressions,
  metrics.clicks,
  metrics.cost_micros,
  metrics.conversions,
  metrics.conversions_value
FROM campaign
WHERE segments.date BETWEEN '{start}' AND '{end}'
  AND campaign.status != 'REMOVED'
""".strip()


def daily_metrics_query(start: date, end: date) -> str:
    """Daily campaign metrics for `start..end` (inclusive, in the account's time zone)."""
    return _DAILY_METRICS.format(start=start.isoformat(), end=end.isoformat())
