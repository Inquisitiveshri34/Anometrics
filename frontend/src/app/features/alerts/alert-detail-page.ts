import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import {
  type Observable,
  catchError,
  combineLatest,
  filter,
  map,
  of,
  startWith,
  switchMap,
} from 'rxjs';
import { type AlertDetail, ApiClient, type Metric, type Series } from '../../core/api/api-client';
import { SeverityBadge } from '../../shared/components/severity-badge/severity-badge';
import { TrendChart } from '../../shared/components/trend-chart/trend-chart';
import { rangeEndingAt } from '../../shared/date-range';
import { formatDay } from '../../shared/format';
import { METRICS, RANGE_DAYS } from '../campaign/campaign-page';
import { statusLabel } from './alert-filters';

/** Days shown after the alert day, so the chart shows what happened next. */
const DAYS_AFTER = 7;
const SEVERITY_RANK = ['critical', 'warning', 'info'];
/** Alert message spec: ties between equally severe anomalies are broken in this order. */
const TIE_BREAK = ['cost', 'conversions', 'clicks', 'cpa', 'cpc', 'cvr', 'ctr', 'impressions'];
const DAY_MS = 24 * 60 * 60 * 1000;

interface Block<T> {
  status: 'loading' | 'ready' | 'error';
  data: T | null;
}
const LOADING: Block<never> = { status: 'loading', data: null };

function load<T>(source: Observable<T>): Observable<Block<T>> {
  return source.pipe(
    map((data): Block<T> => ({ status: 'ready', data })),
    catchError(() => of<Block<T>>({ status: 'error', data: null })),
    startWith<Block<T>>(LOADING),
  );
}

function metricLabel(metric: string): string {
  return METRICS.find((m) => m.value === metric)?.label ?? metric;
}

function sentence(text: string): string {
  const spaced = text.replaceAll('_', ' ');
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function addDays(iso: string, days: number): string {
  return new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY_MS).toISOString().slice(0, 10);
}

const DATE_TIME = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'UTC',
});

/** "3.2× (+220%)": how far the value is from usual; "—" when the usual value was zero. */
function change(ratio: number | null): string {
  if (ratio === null) return '—';
  const percent = Math.round((ratio - 1) * 100);
  const sign = percent > 0 ? '+' : percent < 0 ? '−' : '';
  return `${Number(ratio.toFixed(2))}× (${sign}${Math.abs(percent)}%)`;
}

function transition(from: string | null, to: string | null): string | null {
  if (!from && !to) return null;
  return from ? `${from} → ${to ?? '—'}` : (to ?? null);
}

export interface AnomalyRow {
  metric: string;
  metricLabel: string;
  direction: string;
  observed: string;
  usual: string;
  change: string;
  zScore: string;
  window: string;
  baselineDays: number;
  method: string;
  severity: string;
  retracted: boolean;
}

export interface EventRow {
  label: string;
  at: string;
  datetime: string;
  user: string | null;
  transition: string | null;
  note: string | null;
}

@Component({
  selector: 'app-alert-detail-page',
  imports: [SeverityBadge, TrendChart, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alert-detail-page.html',
  styleUrl: './alert-detail-page.css',
})
export class AlertDetailPage {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly formatDay = formatDay;
  protected readonly statusLabel = statusLabel;

  private readonly params = toSignal(this.route.paramMap, {
    initialValue: this.route.snapshot.paramMap,
  });
  private readonly alertId = computed(() => this.params().get('id') ?? '');

  private readonly block = toSignal(
    toObservable(this.alertId).pipe(switchMap((id) => load(this.api.getAlert(id)))),
    { initialValue: LOADING as Block<AlertDetail> },
  );
  protected readonly alert = computed(() => this.block().data);
  protected readonly failed = computed(() => this.block().status === 'error');

  protected readonly anomalies = computed<AnomalyRow[]>(() =>
    (this.alert()?.anomalies ?? []).map((a) => ({
      metric: a.metric,
      metricLabel: metricLabel(a.metric),
      direction: a.direction,
      observed: a.observed_display,
      usual: a.baseline_display,
      change: change(a.ratio),
      zScore: a.z_score.toFixed(1),
      window: `${formatDay(a.window_start)} – ${formatDay(a.window_end)}`,
      baselineDays: a.baseline_days,
      method: a.method,
      severity: a.severity,
      retracted: a.status !== 'active',
    })),
  );

  protected readonly events = computed<EventRow[]>(() =>
    (this.alert()?.events ?? []).map((e) => ({
      label: sentence(e.type),
      at: DATE_TIME.format(new Date(e.at)) + ' UTC',
      datetime: e.at,
      user: e.user,
      transition: transition(e.from_value, e.to_value),
      note: e.note,
    })),
  );

  /** The headline anomaly's metric: the most severe active anomaly, ties by the spec's metric order. */
  private readonly headlineMetric = computed<Metric | null>(() => {
    const active = (this.alert()?.anomalies ?? []).filter((a) => a.status === 'active');
    const rank = (a: { severity: string; metric: string }) => [
      SEVERITY_RANK.indexOf(a.severity),
      TIE_BREAK.indexOf(a.metric),
    ];
    const [best] = [...active].sort((a, b) => {
      const [sa, ma] = rank(a);
      const [sb, mb] = rank(b);
      return sa - sb || ma - mb;
    });
    return METRICS.find((m) => m.value === best?.metric)?.value ?? null;
  });
  protected readonly chartLabel = computed(() => metricLabel(this.headlineMetric() ?? ''));
  protected readonly chartTitle = computed(
    () => `${this.chartLabel()} for ${this.alert()?.campaign.name ?? ''}`,
  );
  /** 60 days ending a week after the alert day. */
  protected readonly range = computed(() => {
    const day = this.alert()?.metric_date;
    return day ? rangeEndingAt(addDays(day, DAYS_AFTER), RANGE_DAYS) : null;
  });

  private readonly seriesBlock = toSignal(
    combineLatest([
      toObservable(this.alert),
      toObservable(this.headlineMetric),
      toObservable(this.range),
    ]).pipe(
      filter(
        (args): args is [AlertDetail, Metric, NonNullable<ReturnType<typeof this.range>>] =>
          args[0] !== null && args[1] !== null && args[2] !== null,
      ),
      switchMap(([alert, metric, range]) =>
        load<Series>(this.api.getSeries(alert.campaign.id, metric, range)),
      ),
    ),
    { initialValue: LOADING as Block<Series> },
  );
  protected readonly series = computed(() => this.seriesBlock().data);
  protected readonly seriesError = computed(() => this.seriesBlock().status === 'error');

  protected openAlert(id: string): void {
    if (id !== this.alertId()) void this.router.navigate(['/alerts', id]);
  }
}
