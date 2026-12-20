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

/** Decimals needed to write `step` exactly (0.5 → 1, 0.25 → 2, 2 → 0), at most 4. */
export function decimalsForStep(step: number): number {
  const size = Math.abs(step);
  if (!Number.isFinite(size) || size === 0) return 0;
  for (let digits = 0; digits < 4; digits++) {
    const scaled = size * 10 ** digits;
    if (Math.abs(scaled - Math.round(scaled)) < 1e-6) return digits;
  }
  return 4;
}

/** The distance between neighbouring ticks (the smallest positive gap), or null for < 2 ticks. */
export function tickStep(ticks: readonly number[]): number | null {
  let step: number | null = null;
  for (let i = 1; i < ticks.length; i++) {
    const gap = Math.abs(ticks[i] - ticks[i - 1]);
    if (gap > 1e-9 && (step === null || gap < step)) step = gap;
  }
  return step;
}

/**
 * Shorter form of `formatSeriesValue` for axis ticks. Without a `step`, money and counts have no
 * decimals. With the distance between ticks, labels get exactly the decimals the step needs, so
 * neighbouring ticks never read the same (₹8.50, ₹9.00 rather than ₹9, ₹9); large values keep
 * none.
 */
export function formatAxisValue(
  unit: 'currency' | 'count' | 'ratio',
  currencyCode: string,
  value: number,
  step: number | null = null,
): string {
  const decimals = step === null ? 0 : decimalsForStep(step);
  if (unit === 'currency') {
    // Money with any decimals is written with two (₹8.50), whole steps with none.
    const places = decimals === 0 ? 0 : Math.max(decimals, 2);
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currencyCode,
      minimumFractionDigits: places,
      maximumFractionDigits: places,
    }).format(value);
  }
  if (unit === 'count' && step !== null) {
    return new Intl.NumberFormat('en-US', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    })
      .format(value)
      .replace('-', '−');
  }
  if (unit === 'ratio' && step !== null) {
    // Ticks are fractions (0.035 = 3.5%): the step in percentage points decides the decimals.
    const places = Math.max(decimalsForStep(step * 100), 0);
    return new Intl.NumberFormat('en-US', {
      style: 'percent',
      minimumFractionDigits: places,
      maximumFractionDigits: places,
    })
      .format(value)
      .replace('-', '−');
  }
  return formatSeriesValue(unit, currencyCode, value);
}
