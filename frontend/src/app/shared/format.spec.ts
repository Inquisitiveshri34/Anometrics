import { formatAxisValue, formatCount, formatDay, formatSeriesValue } from './format';

describe('formatCount', () => {
  it.each([
    [3957, '3,957'],
    [21901, '21,901'],
    [0, '0'],
    [104.98, '105'],
    [113.9, '113.9'],
    [82.12, '82.1'],
    [628.97, '629'],
    [1234567.04, '1,234,567'],
    [3.5, '3.5'],
    [-1500, '−1,500'],
  ])('formats %s as %s', (value, text) => {
    expect(formatCount(value)).toBe(text);
  });
});

describe('formatDay', () => {
  it('writes a calendar day as day, short month and year', () => {
    expect(formatDay('2026-01-25')).toBe('25 Jan 2026');
  });
});

describe('formatSeriesValue', () => {
  it('formats money, shares and counts by unit', () => {
    expect(formatSeriesValue('currency', 'USD', 1234.5)).toBe('$1,234.50');
    expect(formatSeriesValue('ratio', 'USD', 0.0345)).toBe('3.45%');
    expect(formatSeriesValue('count', 'USD', 3957)).toBe('3,957');
    expect(formatSeriesValue('count', 'USD', null)).toBe('—');
  });
});

describe('formatAxisValue', () => {
  it('drops decimals on money and keeps other units readable', () => {
    expect(formatAxisValue('currency', 'INR', 18000)).toBe('₹18,000');
    expect(formatAxisValue('count', 'INR', 2500)).toBe('2,500');
    expect(formatAxisValue('ratio', 'INR', 0.035)).toBe('3.5%');
  });
});
