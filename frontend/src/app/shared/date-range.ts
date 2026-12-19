export interface IsoRange {
  from: string;
  to: string;
}

const DAY_MS = 24 * 60 * 60 * 1000;

/** The inclusive `days`-day range that ends at `lastDataDate` (YYYY-MM-DD). */
export function rangeEndingAt(lastDataDate: string, days: number): IsoRange {
  const end = Date.parse(`${lastDataDate}T00:00:00Z`);
  const start = new Date(end - (days - 1) * DAY_MS);
  return { from: start.toISOString().slice(0, 10), to: lastDataDate };
}
