import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import type { Series } from '../../../core/api/api-client';
import { formatDay, formatSeriesValue } from '../../format';
import { severityText } from './trend-chart';

@Component({
  selector: 'app-trend-chart-table',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './trend-chart-table.html',
  styleUrl: './trend-chart.css',
})
export class TrendChartTable {
  readonly series = input.required<Series>();
  readonly caption = input.required<string>();

  protected readonly rows = computed(() => {
    const { unit, currency_code: currency, points } = this.series();
    const show = (v: number | null) => formatSeriesValue(unit, currency, v);
    return points.map((p) => ({
      date: p.date,
      day: formatDay(p.date),
      value: show(p.value),
      usual: show(p.baseline),
      range:
        p.band_low === null || p.band_high === null
          ? '—'
          : `${show(p.band_low)} to ${show(p.band_high)}`,
      unusual: p.anomaly ? `${severityText(p.anomaly.severity)} ${p.anomaly.direction}` : '',
    }));
  });
}
