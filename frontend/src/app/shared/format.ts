const GROUPED = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const ONE_DECIMAL = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/**
 * Same rule as the API's `format_count`: thousands separators, and one decimal
 * only when the number is not (nearly) whole, e.g. `3,957`, `104.98` → `105`, `3.5`.
 */
export function formatCount(value: number): string {
  const whole = Math.round(value);
  if (Math.abs(value - whole) < 0.05) return GROUPED.format(whole).replace('-', '−');
  return ONE_DECIMAL.format(value).replace('-', '−');
}

const DAY = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
});

/** `2026-01-25` → `25 Jan 2026` (the date is a calendar day, so no time zone shift). */
export function formatDay(iso: string): string {
  return DAY.format(new Date(`${iso}T00:00:00Z`));
}

/** `2026-01-29T10:00:00Z` → `29 Jan 2026` (the UTC calendar day of a timestamp). */
export function formatDate(timestamp: string): string {
  return DAY.format(new Date(timestamp));
}

const PERCENT = new Intl.NumberFormat('en-US', {
  style: 'percent',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

/** Formats a series value by its unit: money in the account currency, a share as a percent, else a count. */
export function formatSeriesValue(
  unit: 'currency' | 'count' | 'ratio',
  currencyCode: string,
  value: number | null,
): string {
  if (value === null) return '—';
  if (unit === 'ratio') return PERCENT.format(value).replace('-', '−');
  if (unit === 'currency') {
    return new Intl.NumberFormat('en-US', { style: 'currency', currency: currencyCode }).format(
      value,
    );
  }
  return formatCount(value);
}

/** Shorter form of `formatSeriesValue` for axis ticks: money and counts without decimals. */
export function formatAxisValue(
  unit: 'currency' | 'count' | 'ratio',
  currencyCode: string,
  value: number,
): string {
  if (unit === 'currency') {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currencyCode,
      maximumFractionDigits: 0,
    }).format(value);
  }
  return formatSeriesValue(unit, currencyCode, value);
}
