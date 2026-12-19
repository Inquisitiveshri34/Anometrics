import type { Metric } from '../core/api/api-client';

/** The eight metrics, with the plain-language names shown to users. */
export const METRICS: readonly { value: Metric; label: string }[] = [
  { value: 'cost', label: 'Spend' },
  { value: 'clicks', label: 'Clicks' },
  { value: 'impressions', label: 'Impressions' },
  { value: 'ctr', label: 'Click-through rate' },
  { value: 'cpc', label: 'Cost per click' },
  { value: 'conversions', label: 'Conversions' },
  { value: 'cvr', label: 'Conversion rate' },
  { value: 'cpa', label: 'Cost per conversion' },
];

/** Days a trend chart shows. */
export const RANGE_DAYS = 60;

export function metricLabel(metric: string): string {
  return METRICS.find((m) => m.value === metric)?.label ?? metric;
}

/** How a metric is measured; the same split the series endpoint uses for `unit`. */
export function metricUnit(metric: string): 'currency' | 'ratio' | 'count' {
  if (metric === 'cost' || metric === 'cpc' || metric === 'cpa') return 'currency';
  if (metric === 'ctr' || metric === 'cvr') return 'ratio';
  return 'count';
}
