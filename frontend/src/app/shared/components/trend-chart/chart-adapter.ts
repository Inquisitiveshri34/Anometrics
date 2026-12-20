/**
 * The only file that imports the chart library (Chart.js, see OD3 in the decision log).
 * It turns a series response into library options and owns the chart's lifetime.
 */
import {
  CategoryScale,
  Chart,
  type ChartConfiguration,
  Filler,
  LineController,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js';
import type { Series } from '../../../core/api/api-client';
import { formatAxisValue, formatDay, formatSeriesValue, tickStep } from '../../format';

Chart.register(
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  CategoryScale,
  Filler,
  Tooltip,
);

type Point = Series['points'][number];
type Anomaly = NonNullable<Point['anomaly']>;

export interface DayRange {
  from: string;
  to: string;
}

/** Dataset positions in the chart; the band is the area between `LOW` and `HIGH`. */
export const DATASET = { LOW: 0, HIGH: 1, BASELINE: 2, VALUE: 3 } as const;

const SEVERITY_COLOR: Record<string, string> = {
  critical: '#b42318',
  warning: '#b54708',
  info: '#175cd3',
};
/** Shape differs per severity so colour is never the only cue. */
const SEVERITY_SHAPE: Record<string, 'triangle' | 'rect' | 'rectRot'> = {
  critical: 'triangle',
  warning: 'rect',
  info: 'rectRot',
};
const LINE_COLOR = '#1f5fd1';
const BASELINE_COLOR = '#5c6370';
const BAND_FILL = 'rgba(31, 95, 209, 0.14)';

const DAY_MS = 24 * 60 * 60 * 1000;

/** Every calendar day from `from` to `to`, inclusive (YYYY-MM-DD). */
function eachDay(from: string, to: string): string[] {
  const days: string[] = [];
  const end = Date.parse(`${to}T00:00:00Z`);
  for (let t = Date.parse(`${from}T00:00:00Z`); t <= end; t += DAY_MS) {
    days.push(new Date(t).toISOString().slice(0, 10));
  }
  return days;
}

/** The dates on the x axis: the whole range when given, so days without data are visible gaps. */
/** Below this height (in value units) whole-number ticks would be too few to read. */
const WHOLE_STEP_MIN_SPAN = 4;

export function axisDays(series: Series, range: DayRange | null): string[] {
  const dates = series.points.map((p) => p.date);
  if (range) {
    // Start at the later of the range start and the first day with data: no empty space before it.
    const first = dates.length && dates[0] > range.from ? dates[0] : range.from;
    return eachDay(first, range.to);
  }
  return dates.length ? eachDay(dates[0], dates[dates.length - 1]) : [];
}

export function buildChartConfig(
  series: Series,
  range: DayRange | null,
  metricLabel: string,
  onSelect?: (alertId: string) => void,
): ChartConfiguration<'line', (number | null)[], string> {
  const days = axisDays(series, range);
  const byDate = new Map(series.points.map((p) => [p.date, p]));
  const pick = (read: (p: Point) => number | null): (number | null)[] =>
    days.map((day) => {
      const point = byDate.get(day);
      return point ? read(point) : null;
    });
  // Height of the plotted values (the normal range included): decides whether whole-number ticks fit.
  // None of the metrics can be negative, so the normal range is cut off at zero (a wide band
  // around a small usual value would otherwise reach below it).
  const bandLow = pick((p) => (p.band_low === null ? null : Math.max(0, p.band_low)));
  const plotted = [...pick((p) => p.value), ...bandLow, ...pick((p) => p.band_high)].filter(
    (v): v is number => v !== null,
  );
  const valueSpan = plotted.length > 0 ? Math.max(...plotted) - Math.min(...plotted) : 0;
  const anomalyAt = (index: number): Anomaly | null => byDate.get(days[index])?.anomaly ?? null;
  const money = (v: number | null) => formatSeriesValue(series.unit, series.currency_code, v);
  const severityAt = (index: number) => anomalyAt(index)?.severity ?? null;

  return {
    type: 'line',
    data: {
      labels: days,
      datasets: [
        {
          label: 'Normal range, low',
          data: bandLow,
          borderWidth: 0,
          pointRadius: 0,
          pointHitRadius: 0,
          fill: false,
        },
        {
          label: 'Normal range, high',
          data: pick((p) => p.band_high),
          borderWidth: 0,
          pointRadius: 0,
          pointHitRadius: 0,
          backgroundColor: BAND_FILL,
          fill: '-1',
        },
        {
          label: 'Usual',
          data: pick((p) => p.baseline),
          borderColor: BASELINE_COLOR,
          borderWidth: 1.5,
          borderDash: [6, 4],
          pointRadius: 0,
          pointHitRadius: 0,
          fill: false,
        },
        {
          label: metricLabel,
          data: pick((p) => p.value),
          borderColor: LINE_COLOR,
          backgroundColor: LINE_COLOR,
          borderWidth: 2,
          spanGaps: false,
          fill: false,
          pointRadius: (ctx) => (severityAt(ctx.dataIndex) ? 8 : 2),
          pointHoverRadius: (ctx) => (severityAt(ctx.dataIndex) ? 10 : 4),
          pointStyle: (ctx) => {
            const severity = severityAt(ctx.dataIndex);
            return severity ? (SEVERITY_SHAPE[severity] ?? 'triangle') : 'circle';
          },
          pointBackgroundColor: (ctx) => {
            const severity = severityAt(ctx.dataIndex);
            return severity ? (SEVERITY_COLOR[severity] ?? SEVERITY_COLOR['critical']) : LINE_COLOR;
          },
          pointBorderColor: '#ffffff',
          pointBorderWidth: (ctx) => (severityAt(ctx.dataIndex) ? 1.5 : 0),
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: 'index', intersect: false },
      onClick: (event, _elements, chart) => {
        const hit = chart.getElementsAtEventForMode(
          event as unknown as Event,
          'nearest',
          { intersect: true },
          false,
        );
        const element = hit.find((e) => e.datasetIndex === DATASET.VALUE);
        const alertId = element ? anomalyAt(element.index)?.alert_id : null;
        if (alertId && onSelect) onSelect(alertId);
      },
      scales: {
        x: {
          ticks: {
            autoSkip: true,
            maxTicksLimit: 8,
            maxRotation: 0,
            callback: (_value, index) => formatDay(days[index]).replace(/ \d{4}$/, ''),
          },
          grid: { display: false },
        },
        y: {
          beginAtZero: false,
          // Never let the axis start below zero, whatever the band or the autoscale says.
          afterDataLimits: (axis) => {
            if (axis.min < 0) axis.min = 0;
          },
          ticks: {
            // Whole-number steps whenever the range is wide enough; otherwise the labels below
            // show the decimals the step needs, so no two ticks read the same.
            ...(series.unit !== 'ratio' && valueSpan >= WHOLE_STEP_MIN_SPAN
              ? { precision: 0 }
              : {}),
            callback: (value, _index, ticks) =>
              formatAxisValue(
                series.unit,
                series.currency_code,
                Number(value),
                tickStep(ticks.map((t) => t.value)),
              ),
          },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          filter: (item) => item.datasetIndex !== DATASET.LOW && item.datasetIndex !== DATASET.HIGH,
          callbacks: {
            title: (items) => (items.length ? formatDay(days[items[0].dataIndex]) : ''),
            label: (item) => `${item.dataset.label}: ${money(item.parsed.y)}`,
            afterBody: (items) => {
              const anomaly = items.length ? anomalyAt(items[0].dataIndex) : null;
              return anomaly ? [`Unusual: ${anomaly.severity} ${anomaly.direction}`] : [];
            },
          },
        },
      },
    },
  };
}

export interface TrendChartHandle {
  destroy(): void;
}

/** Draws the chart on a canvas. Returns a no-op handle when the canvas cannot draw (e.g. tests). */
export function createTrendChart(
  canvas: HTMLCanvasElement,
  series: Series,
  range: DayRange | null,
  metricLabel: string,
  onSelect: (alertId: string) => void,
): TrendChartHandle {
  if (!canvas.getContext('2d')) return { destroy: () => undefined };
  const chart = new Chart(canvas, buildChartConfig(series, range, metricLabel, onSelect));
  return { destroy: () => chart.destroy() };
}
