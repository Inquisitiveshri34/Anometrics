import type { Series } from '../../../core/api/api-client';
import { DATASET, axisDays, buildChartConfig } from './chart-adapter';

function point(
  date: string,
  extra: Partial<Series['points'][number]> = {},
): Series['points'][number] {
  return {
    date,
    value: 10,
    is_filled: false,
    baseline: 9,
    band_low: 5,
    band_high: 13,
    anomaly: null,
    ...extra,
  };
}

function series(points: Series['points']): Series {
  return {
    campaign_id: 'c1',
    metric: 'cost',
    unit: 'count',
    currency_code: 'USD',
    settings: { method: 'zscore', window_days: 14, threshold: 3 },
    points,
  };
}

describe('buildChartConfig', () => {
  it('builds the band from band_low and band_high', () => {
    const config = buildChartConfig(
      series([point('2026-01-01'), point('2026-01-02')]),
      null,
      'Spend',
    );
    expect(config.data.datasets[DATASET.LOW].data).toEqual([5, 5]);
    expect(config.data.datasets[DATASET.HIGH].data).toEqual([13, 13]);
    expect(config.data.datasets[DATASET.HIGH].fill).toBe('-1');
    expect(config.data.datasets[DATASET.BASELINE].data).toEqual([9, 9]);
    expect(config.data.datasets[DATASET.VALUE].data).toEqual([10, 10]);
  });

  it('cuts the normal range off at zero and never lets the y-axis go below it', () => {
    const wide = point('2026-01-01', { value: 3, baseline: 4, band_low: -200, band_high: 90 });
    const config = buildChartConfig(
      series([wide, point('2026-01-02')]),
      null,
      'Cost per conversion',
    );
    expect(config.data.datasets[DATASET.LOW].data).toEqual([0, 5]);
    expect(config.data.datasets[DATASET.HIGH].data).toEqual([90, 13]);

    const y = config.options?.scales?.['y'] as {
      afterDataLimits: (axis: { min: number; max: number }) => void;
    };
    const below = { min: -215, max: 100 };
    y.afterDataLimits(below);
    expect(below.min).toBe(0);
    const above = { min: 6, max: 10 };
    y.afterDataLimits(above);
    expect(above).toEqual({ min: 6, max: 10 });
  });

  it('draws no band segment where the baseline is null', () => {
    const learning = point('2026-01-02', { baseline: null, band_low: null, band_high: null });
    const config = buildChartConfig(series([point('2026-01-01'), learning]), null, 'Spend');
    expect(config.data.datasets[DATASET.LOW].data).toEqual([5, null]);
    expect(config.data.datasets[DATASET.HIGH].data).toEqual([13, null]);
    expect(config.data.datasets[DATASET.BASELINE].data).toEqual([9, null]);
  });

  it('flags anomaly points with a distinct shape and colour per severity', () => {
    const spike = point('2026-01-02', {
      anomaly: { alert_id: 'a1', severity: 'critical', direction: 'spike', z_score: 9 },
    });
    const config = buildChartConfig(series([point('2026-01-01'), spike]), null, 'Spend');
    const value = config.data.datasets[DATASET.VALUE] as unknown as Record<
      string,
      (c: unknown) => unknown
    >;
    const at = (dataIndex: number) => ({ dataIndex });
    expect(value['pointStyle'](at(0))).toBe('circle');
    expect(value['pointStyle'](at(1))).toBe('triangle');
    expect(value['pointBackgroundColor'](at(1))).not.toBe(value['pointBackgroundColor'](at(0)));
    expect(value['pointRadius'](at(1))).toBeGreaterThan(value['pointRadius'](at(0)) as number);
  });

  it('turns days without data into gaps', () => {
    const config = buildChartConfig(
      series([point('2026-01-01'), point('2026-01-04')]),
      { from: '2026-01-01', to: '2026-01-05' },
      'Spend',
    );
    expect(config.data.labels).toEqual([
      '2026-01-01',
      '2026-01-02',
      '2026-01-03',
      '2026-01-04',
      '2026-01-05',
    ]);
    expect(config.data.datasets[DATASET.VALUE].data).toEqual([10, null, null, 10, null]);
    expect(config.data.datasets[DATASET.VALUE].spanGaps).toBe(false);
  });
});

describe('axisDays', () => {
  it('spans the first to the last point when no range is given', () => {
    expect(axisDays(series([point('2026-01-01'), point('2026-01-03')]), null)).toEqual([
      '2026-01-01',
      '2026-01-02',
      '2026-01-03',
    ]);
  });

  it('is empty without points or range', () => {
    expect(axisDays(series([]), null)).toEqual([]);
  });
});

describe('axisDays start', () => {
  it('starts at the first day with data when that is later than the range start', () => {
    const days = axisDays(series([point('2026-01-03'), point('2026-01-04')]), {
      from: '2025-12-30',
      to: '2026-01-05',
    });
    expect(days[0]).toBe('2026-01-03');
    expect(days[days.length - 1]).toBe('2026-01-05');
  });

  it('keeps the range start when data begins earlier', () => {
    const days = axisDays(series([point('2025-12-01')]), { from: '2025-12-30', to: '2026-01-01' });
    expect(days[0]).toBe('2025-12-30');
  });
});
