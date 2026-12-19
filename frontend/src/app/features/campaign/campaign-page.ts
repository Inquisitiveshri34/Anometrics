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
import { ActivatedRoute, Router } from '@angular/router';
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
import { ApiClient, type Campaign, type Metric, type Series } from '../../core/api/api-client';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { NotFound } from '../../shared/components/not-found/not-found';
import { TrendChart } from '../../shared/components/trend-chart/trend-chart';
import { TrendChartTable } from '../../shared/components/trend-chart/trend-chart-table';
import { rangeEndingAt } from '../../shared/date-range';
import { formatDate } from '../../shared/format';
import { MuteDialog } from '../alerts/mute-dialog';
import { METRICS, RANGE_DAYS } from '../../shared/metrics';

const DEFAULT_METRIC: Metric = 'cost';
/** Days of history a campaign needs before a normal range can be drawn. */
const LEARNING_DAYS = 7;

interface Block<T> {
  status: 'loading' | 'ready' | 'not-found' | 'error';
  data: T | null;
}
const LOADING: Block<never> = { status: 'loading', data: null };

function load<T>(source: Observable<T>): Observable<Block<T>> {
  return source.pipe(
    map((data): Block<T> => ({ status: 'ready', data })),
    catchError((error: unknown) =>
      of<Block<T>>({
        status: error instanceof HttpErrorResponse && error.status === 404 ? 'not-found' : 'error',
        data: null,
      }),
    ),
    startWith<Block<T>>(LOADING),
  );
}

@Component({
  selector: 'app-campaign-page',
  imports: [TrendChart, TrendChartTable, EmptyState, NotFound, MuteDialog],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './campaign-page.html',
  styleUrl: './campaign-page.css',
})
export class CampaignPage {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly context = inject(AccountContext);

  protected readonly metrics = METRICS;
  protected readonly showTable = signal(false);

  private readonly params = toSignal(this.route.paramMap, {
    initialValue: this.route.snapshot.paramMap,
  });
  private readonly queryParams = toSignal(this.route.queryParamMap, {
    initialValue: this.route.snapshot.queryParamMap,
  });

  private readonly campaignId = computed(() => this.params().get('id') ?? '');
  protected readonly metric = computed<Metric>(() => {
    const value = this.queryParams().get('metric');
    return METRICS.find((m) => m.value === value)?.value ?? DEFAULT_METRIC;
  });
  protected readonly metricLabel = computed(
    () => METRICS.find((m) => m.value === this.metric())?.label ?? '',
  );

  private readonly campaignBlock = toSignal(
    toObservable(this.campaignId).pipe(switchMap((id) => load(this.api.getCampaign(id)))),
    { initialValue: LOADING as Block<Campaign> },
  );
  protected readonly campaign = computed(() => this.campaignBlock().data);
  /** "Muted until 29 Jan 2026" while the campaign has an active mute, else null. */
  protected readonly mutedLabel = computed(() => {
    const until = this.campaign()?.muted_until;
    return until ? `Muted until ${formatDate(until)}` : null;
  });
  protected readonly campaignNotFound = computed(() => this.campaignBlock().status === 'not-found');
  protected readonly campaignError = computed(() => this.campaignBlock().status === 'error');

  /** The campaign's account, once both the campaign and the account list are known. */
  private readonly account = computed(() => {
    const accountId = this.campaign()?.account_id;
    return this.context.accounts().find((a) => a.id === accountId) ?? null;
  });

  /** 60 days ending at the account's last data day; null while unknown or without data. */
  protected readonly range = computed(() => {
    const last = this.account()?.last_data_date;
    return last ? rangeEndingAt(last, RANGE_DAYS) : null;
  });
  protected readonly noData = computed(
    () => this.campaign() !== null && this.account() !== null && this.range() === null,
  );

  private readonly seriesBlock = toSignal(
    combineLatest([
      toObservable(this.campaignId),
      toObservable(this.metric),
      toObservable(this.range),
    ]).pipe(
      filter(
        (args): args is [string, Metric, NonNullable<ReturnType<typeof this.range>>] =>
          args[2] !== null,
      ),
      switchMap(([id, metric, range]) => load(this.api.getSeries(id, metric, range))),
    ),
    { initialValue: LOADING as Block<Series> },
  );
  protected readonly series = computed(() => this.seriesBlock().data);
  protected readonly seriesLoading = computed(
    () => !this.noData() && !this.campaignError() && this.seriesBlock().status === 'loading',
  );
  protected readonly seriesError = computed(() => {
    const status = this.seriesBlock().status;
    return status === 'error' || status === 'not-found';
  });

  /** Shown while no point has a baseline yet. */
  protected readonly learningDays = computed<number | null>(() => {
    const series = this.series();
    if (!series || series.points.some((p) => p.baseline !== null)) return null;
    const seen = series.points.filter((p) => p.value !== null).length;
    return Math.min(seen, LEARNING_DAYS);
  });
  protected readonly learningDaysTotal = LEARNING_DAYS;

  protected readonly title = computed(
    () => `${this.metricLabel()} for ${this.campaign()?.name ?? ''}`,
  );

  /**
   * True when the page was opened with `?mute=1` (the link in alert emails): the page then shows
   * the mute controls, and the dialog opens by itself if the campaign is not muted yet.
   */
  protected readonly muteFlow = signal(false);

  /** Campaign ids whose account the header switcher has been aligned with. */
  private syncedFor: string | null = null;

  constructor() {
    if (this.route.snapshot.queryParamMap.get('mute') === '1') {
      this.muteFlow.set(true);
      // The flag has done its job; keep it out of the address bar (and out of the history).
      void this.router.navigate([], {
        relativeTo: this.route,
        queryParams: { mute: null },
        queryParamsHandling: 'merge',
        replaceUrl: true,
      });
    }
    // A campaign belongs to one account: show that account in the switcher and the URL, once per
    // campaign, so the user can still switch accounts afterwards.
    effect(() => {
      const account = this.account();
      const campaignId = this.campaignId();
      if (!account || this.syncedFor === campaignId) return;
      this.syncedFor = campaignId;
      untracked(() => this.context.select(account.id, { replaceUrl: true }));
    });
  }

  protected chooseMetric(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { metric: value },
      queryParamsHandling: 'merge',
    });
  }

  protected toggleTable(): void {
    this.showTable.update((on) => !on);
  }

  protected openAlert(alertId: string): void {
    void this.router.navigate(['/alerts', alertId]);
  }
}
