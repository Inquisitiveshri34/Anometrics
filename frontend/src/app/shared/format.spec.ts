import { formatCount } from './format';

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
