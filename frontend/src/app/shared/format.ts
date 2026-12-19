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
