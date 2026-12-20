import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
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
import { AccountContext } from '../../core/account-context';
import {
  type AlertDetail,
  ApiClient,
  type Campaign,
  type Metric,
  type Series,
} from '../../core/api/api-client';
import { NotFound } from '../../shared/components/not-found/not-found';
import { SeverityBadge } from '../../shared/components/severity-badge/severity-badge';
import { TrendChart } from '../../shared/components/trend-chart/trend-chart';
import { rangeEndingAt } from '../../shared/date-range';
import { formatAxisValue, formatDay, formatSeriesValue } from '../../shared/format';
import { METRICS, RANGE_DAYS, metricLabel, metricUnit } from '../../shared/metrics';
import { AlertStatusActions } from './alert-status-actions';
import { statusLabel } from './alert-filters';
import { MuteDialog } from './mute-dialog';

/** Days shown after the alert day, so the chart shows what happened next. */
const DAYS_AFTER = 7;
const SEVERITY_RANK = ['critical', 'warning', 'info'];
/** Alert message spec: ties between equally severe anomalies are broken in this order. */
const TIE_BREAK = ['cost', 'conversions', 'clicks', 'cpa', 'cpc', 'cvr', 'ctr', 'impressions'];
const DAY_MS = 24 * 60 * 60 * 1000;

interface Block<T> {
  status: 'loading' | 'ready' | 'not-found' | 'error';
  data: T | null;
}
const LOADING: Block<never> = { status: 'loading', data: null };

function isNotFound(error: unknown): boolean {
  return error instanceof HttpErrorResponse && error.status === 404;
}

function load<T>(source: Observable<T>): Observable<Block<T>> {
  return source.pipe(
    map((data): Block<T> => ({ status: 'ready', data })),
    catchError((error: unknown) =>
      of<Block<T>>({ status: isNotFound(error) ? 'not-found' : 'error', data: null }),
    ),
    startWith<Block<T>>(LOADING),
  );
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
  spread: string;
  /** The raw spread, only when it differs from the one the z-score used. */
  rawSpread: string | null;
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

export interface DeliveryRow {
  channel: 'in_app' | 'email';
  /** "Email sent to m***@example.com", "Email not delivered", "Email not sent". */
  text: string;
  state: 'ok' | 'failed' | 'none';
}

interface NotificationLike {
  channel: string;
  recipient: string;
  status: string;
  /** The alert's severity when the notification was made; a higher one is an update. */
  severity: string;
}

const SEVERITY_ORDER = ['info', 'warning', 'critical'];

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

function unique(values: readonly string[]): string[] {
  return [...new Set(values)];
}

/**
 * One line per channel: what happened to the notification(s) of this alert.
 *
 * When the severity rises, every person gets a second notification (an update), so people and
 * recipients are counted once: in-app by the notifications of the highest severity, email by
 * address, with the number of updates after it.
 */
export function deliveryRows(notifications: readonly NotificationLike[]): DeliveryRow[] {
  const rows: DeliveryRow[] = [];

  const inApp = notifications.filter((n) => n.channel === 'in_app');
  const inAppSent = inApp.filter((n) => n.status === 'sent');
  if (inAppSent.length > 0) {
    const top = Math.max(...inAppSent.map((n) => SEVERITY_ORDER.indexOf(n.severity)));
    const people = inAppSent.filter((n) => SEVERITY_ORDER.indexOf(n.severity) === top).length;
    rows.push({
      channel: 'in_app',
      text: `In-app: sent to ${plural(people, 'person', 'people')}`,
      state: 'ok',
    });
  } else if (inApp.some((n) => n.status === 'skipped_muted')) {
    rows.push({ channel: 'in_app', text: 'In-app: not sent (campaign muted)', state: 'none' });
  } else {
    rows.push({ channel: 'in_app', text: 'In-app: not sent', state: 'none' });
  }

  const email = notifications.filter((n) => n.channel === 'email');
  const sent = email.filter((n) => n.status === 'sent');
  const failed = email.filter((n) => n.status === 'failed');
  if (failed.length > 0) {
    const missed = unique(failed.map((n) => n.recipient));
    const detail =
      sent.length > 0
        ? ` to ${plural(missed.length, 'recipient', 'recipients')} (${missed.join(', ')})`
        : '';
    rows.push({ channel: 'email', text: `Email not delivered${detail}`, state: 'failed' });
  } else if (sent.length > 0) {
    const updates = unique(sent.map((n) => n.severity)).length - 1;
    const note = updates > 0 ? ` (alert + ${plural(updates, 'update', 'updates')})` : '';
    rows.push({
      channel: 'email',
      text: `Email sent to ${unique(sent.map((n) => n.recipient)).join(', ')}${note}`,
      state: 'ok',
    });
  } else if (email.some((n) => n.status === 'skipped_muted')) {
    rows.push({ channel: 'email', text: 'Email not sent (campaign muted)', state: 'none' });
  } else {
    rows.push({ channel: 'email', text: 'Email not sent', state: 'none' });
  }
  return rows;
}

@Component({
  selector: 'app-alert-detail-page',
  imports: [NotFound, SeverityBadge, TrendChart, RouterLink, AlertStatusActions, MuteDialog],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alert-detail-page.html',
  styleUrl: './alert-detail-page.css',
})
export class AlertDetailPage {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly context = inject(AccountContext);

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
  /** The alert as returned by the last status change (replaces the loaded copy for this id). */
  private readonly updated = signal<AlertDetail | null>(null);
  protected readonly alert = computed(() => {
    const changed = this.updated();
    return changed && changed.id === this.alertId() ? changed : this.block().data;
  });
  protected readonly notFound = computed(() => this.block().status === 'not-found');
  protected readonly failed = computed(() => this.block().status === 'error');

  /** Only needed for the currency of money amounts. */
  private readonly campaign = toSignal(
    toObservable(this.alert).pipe(
      filter((alert): alert is AlertDetail => alert !== null),
      switchMap((alert) =>
        this.api.getCampaign(alert.campaign.id).pipe(catchError(() => of(null))),
      ),
    ),
    { initialValue: null as Campaign | null },
  );

  protected readonly anomalies = computed<AnomalyRow[]>(() => {
    const currency = this.campaign()?.currency_code ?? null;
    const spread = (metric: string, value: number): string => {
      const unit = metricUnit(metric);
      // A money amount cannot be written without its currency, so wait for the campaign.
      if (unit === 'currency' && currency === null) return '…';
      // Whole currency units like the baseline, but keep the decimals of a small amount.
      return unit === 'currency' && Math.abs(value) >= 10
        ? formatAxisValue(unit, currency ?? '', value)
        : formatSeriesValue(unit, currency ?? '', value);
    };
    return (this.alert()?.anomalies ?? []).map((a) => ({
      metric: a.metric,
      metricLabel: metricLabel(a.metric),
      direction: a.direction,
      observed: a.observed_display,
      usual: a.baseline_display,
      change: change(a.ratio),
      spread: spread(a.metric, a.spread_effective),
      rawSpread: a.spread === a.spread_effective ? null : spread(a.metric, a.spread),
      zScore: a.z_score.toFixed(1),
      window: `${formatDay(a.window_start)} – ${formatDay(a.window_end)}`,
      baselineDays: a.baseline_days,
      method: a.method,
      severity: a.severity,
      retracted: a.status !== 'active',
    }));
  });

  protected readonly deliveries = computed<DeliveryRow[]>(() =>
    deliveryRows(this.alert()?.notifications ?? []),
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

  constructor() {
    // The alert belongs to one account: show it in the switcher and the URL (once per alert), so
    // the header and the Overview link match. The user can still switch afterwards.
    let syncedFor: string | null = null;
    effect(() => {
      const alert = this.alert();
      if (!alert || syncedFor === alert.id) return;
      syncedFor = alert.id;
      untracked(() => this.context.select(alert.account.id, { replaceUrl: true }));
    });
  }

  protected onStatusChanged(alert: AlertDetail): void {
    this.updated.set(alert);
  }

  protected openAlert(id: string): void {
    if (id !== this.alertId()) void this.router.navigate(['/alerts', id]);
  }
}
