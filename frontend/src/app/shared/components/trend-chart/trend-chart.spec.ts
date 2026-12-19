import { TestBed } from '@angular/core/testing';
import type { Series } from '../../../core/api/api-client';
import { TrendChart } from './trend-chart';

type SeriesPoint = Series['points'][number];

function point(date: string, anomaly: SeriesPoint['anomaly'] = null): SeriesPoint {
  return { date, value: 1, is_filled: false, baseline: 1, band_low: 0, band_high: 2, anomaly };
}

const SERIES: Series = {
  campaign_id: 'c1',
  metric: 'cost',
  unit: 'count',
  currency_code: 'USD',
  settings: { method: 'zscore', window_days: 14, threshold: 3 },
  points: [
    point('2026-01-24'),
    point('2026-01-25', { alert_id: 'al-1', severity: 'critical', direction: 'spike', z_score: 9 }),
    point('2026-01-26', { alert_id: 'al-2', severity: 'warning', direction: 'drop', z_score: -4 }),
  ],
};

function setup(series: Series = SERIES) {
  const fixture = TestBed.createComponent(TrendChart);
  fixture.componentRef.setInput('series', series);
  fixture.componentRef.setInput('title', 'Spend for Campaign X');
  fixture.componentRef.setInput('metricLabel', 'Spend');
  const emitted: string[] = [];
  fixture.componentInstance.anomalySelected.subscribe((id) => emitted.push(id));
  fixture.detectChanges();
  return { fixture, emitted, root: fixture.nativeElement as HTMLElement };
}

describe('TrendChart', () => {
  it('emits anomalySelected with the alert id when a marker button is clicked', () => {
    const { fixture, emitted, root } = setup();
    const buttons = root.querySelectorAll<HTMLButtonElement>('[data-testid="anomaly-marker"]');
    expect(buttons.length).toBe(2);
    buttons[1].click();
    fixture.detectChanges();
    expect(emitted).toEqual(['al-2']);
  });

  it('writes severity, direction and date in the marker text', () => {
    const { root } = setup();
    const first = root.querySelector('[data-testid="anomaly-marker"]')!;
    expect(first.textContent).toContain('▲ Critical spike on 25 Jan 2026');
  });

  it('counts the unusual days in the aria-label summary', () => {
    const { root } = setup();
    const chart = root.querySelector('[data-testid="trend-chart"]')!;
    expect(chart.getAttribute('role')).toBe('img');
    expect(chart.getAttribute('aria-label')).toBe('Spend for Campaign X, 2 unusual days');
  });

  it('says so when there are no unusual days and shows no marker list', () => {
    const { root } = setup({ ...SERIES, points: [point('2026-01-24')] });
    expect(root.querySelector('[data-testid="trend-chart"]')!.getAttribute('aria-label')).toBe(
      'Spend for Campaign X, no unusual days',
    );
    expect(root.querySelector('[data-testid="anomaly-markers"]')).toBeNull();
  });
});
