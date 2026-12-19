import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  computed,
  effect,
  inject,
  input,
  output,
  viewChild,
} from '@angular/core';
import type { Series } from '../../../core/api/api-client';
import { formatDay } from '../../format';
import { type DayRange, type TrendChartHandle, createTrendChart } from './chart-adapter';

const ICON: Record<string, string> = { critical: '▲', warning: '●', info: '◆' };

export function severityText(severity: string): string {
  return severity.charAt(0).toUpperCase() + severity.slice(1);
}

export interface AnomalyMarker {
  date: string;
  alertId: string | null;
  text: string;
}

@Component({
  selector: 'app-trend-chart',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './trend-chart.html',
  styleUrl: './trend-chart.css',
})
export class TrendChart {
  readonly series = input.required<Series>();
  readonly range = input<DayRange | null>(null);
  /** What is plotted, for the summary read out by screen readers, e.g. "Spend for Campaign X". */
  readonly title = input.required<string>();
  readonly metricLabel = input.required<string>();
  readonly anomalySelected = output<string>();

  private readonly canvas = viewChild<ElementRef<HTMLCanvasElement>>('canvas');
  private handle: TrendChartHandle | null = null;

  protected readonly markers = computed<AnomalyMarker[]>(() =>
    this.series()
      .points.filter((p) => p.anomaly !== null)
      .map((p) => {
        const a = p.anomaly!;
        return {
          date: p.date,
          alertId: a.alert_id,
          text: `${ICON[a.severity] ?? ''} ${severityText(a.severity)} ${a.direction} on ${formatDay(p.date)}`.trim(),
        };
      }),
  );

  protected readonly summary = computed(() => {
    const n = this.markers().length;
    const days = n === 0 ? 'no unusual days' : `${n} unusual ${n === 1 ? 'day' : 'days'}`;
    return `${this.title()}, ${days}`;
  });

  constructor() {
    effect(() => {
      const canvas = this.canvas()?.nativeElement;
      const series = this.series();
      const range = this.range();
      const label = this.metricLabel();
      this.handle?.destroy();
      this.handle = canvas
        ? createTrendChart(canvas, series, range, label, (id) => this.anomalySelected.emit(id))
        : null;
    });
    inject(DestroyRef).onDestroy(() => this.handle?.destroy());
  }

  protected select(marker: AnomalyMarker): void {
    if (marker.alertId) this.anomalySelected.emit(marker.alertId);
  }
}
