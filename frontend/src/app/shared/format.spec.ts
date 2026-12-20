import {
  decimalsForStep,
  formatAxisValue,
  formatCount,
  formatDay,
  formatSeriesValue,
  tickStep,
} from './format';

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

describe('axis tick labels never repeat', () => {
  const labels = (ticks: number[], unit: 'currency' | 'count' | 'ratio' = 'currency') =>
    ticks.map((t) => formatAxisValue(unit, 'INR', t, tickStep(ticks)));

  it('small range (cost per click ₹6–₹10, step 0.5) shows the decimals the step needs', () => {
    const ticks = [6, 6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10];
    const text = labels(ticks);
    expect(text).toEqual([
      '₹6.00',
      '₹6.50',
      '₹7.00',
      '₹7.50',
      '₹8.00',
      '₹8.50',
      '₹9.00',
      '₹9.50',
      '₹10.00',
    ]);
    expect(new Set(text).size).toBe(text.length);
  });

  it('whole-number steps stay whole', () => {
    expect(labels([6, 7, 8, 9, 10])).toEqual(['₹6', '₹7', '₹8', '₹9', '₹10']);
  });

  it('large range (spend ₹0–₹18,000) has no decimals', () => {
    const ticks = [0, 3000, 6000, 9000, 12000, 15000, 18000];
    const text = labels(ticks);
    expect(text[1]).toBe('₹3,000');
    expect(text[6]).toBe('₹18,000');
    expect(text.every((t) => !t.includes('.'))).toBe(true);
  });

  it('large counts have no decimals; small counts and ratios get what their step needs', () => {
    expect(labels([0, 500, 1000, 1500], 'count')).toEqual(['0', '500', '1,000', '1,500']);
    expect(labels([1, 1.5, 2], 'count')).toEqual(['1.0', '1.5', '2.0']);
    expect(labels([0.03, 0.0325, 0.035], 'ratio')).toEqual(['3.00%', '3.25%', '3.50%']);
  });

  it('without a step it keeps the old whole-number form', () => {
    expect(formatAxisValue('currency', 'INR', 18000)).toBe('₹18,000');
  });

  it('measures steps and decimals', () => {
    expect(tickStep([0, 0.5, 1])).toBe(0.5);
    expect(tickStep([3])).toBeNull();
    expect(decimalsForStep(0.5)).toBe(1);
    expect(decimalsForStep(0.25)).toBe(2);
    expect(decimalsForStep(2)).toBe(0);
    expect(decimalsForStep(0.1 + 0.2)).toBe(1);
  });
});
