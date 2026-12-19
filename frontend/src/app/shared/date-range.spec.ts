import { rangeEndingAt } from './date-range';

describe('rangeEndingAt', () => {
  it.each([
    [7, '2026-02-08'],
    [14, '2026-02-01'],
    [30, '2026-01-16'],
  ])('covers %i days ending at the given date', (days, from) => {
    expect(rangeEndingAt('2026-02-14', days)).toEqual({ from, to: '2026-02-14' });
  });

  it('crosses a year boundary', () => {
    expect(rangeEndingAt('2026-01-03', 7)).toEqual({ from: '2025-12-28', to: '2026-01-03' });
  });
});
