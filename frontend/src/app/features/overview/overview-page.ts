import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { type Observable, catchError, map, of, startWith, switchMap } from 'rxjs';
import { ApiClient, type AlertPage, type CampaignPage, type Kpis } from '../../core/api/api-client';
import { AccountContext } from '../../core/account-context';
import { KpiCard } from '../../shared/components/kpi-card/kpi-card';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { rangeEndingAt } from '../../shared/date-range';
import { CampaignTable } from './campaign-table';
import { LatestAlerts } from './latest-alerts';

export const RANGE_OPTIONS = [7, 14, 30] as const;
const DEFAULT_RANGE = 7;
const KPI_ORDER = ['cost', 'clicks', 'conversions', 'cpa'] as const;

interface Request {
  accountId: string;
  from: string;
  to: string;
}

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

@Component({
  selector: 'app-overview-page',
  imports: [KpiCard, CampaignTable, LatestAlerts, EmptyState],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './overview-page.html',
  styleUrl: './overview-page.css',
})
export class OverviewPage {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  protected readonly context = inject(AccountContext);

  protected readonly rangeOptions = RANGE_OPTIONS;
  protected readonly kpiOrder = KPI_ORDER;

  private readonly queryParams = toSignal(this.route.queryParamMap, {
    initialValue: this.route.snapshot.queryParamMap,
  });

  protected readonly days = computed(() => {
    const value = Number(this.queryParams().get('range'));
    return (RANGE_OPTIONS as readonly number[]).includes(value) ? value : DEFAULT_RANGE;
  });

  /** Null until an account with data is known. The range ends at its last data day. */
  private readonly request = computed<Request | null>(() => {
    const account = this.context.selectedAccount();
    if (!account?.last_data_date) return null;
    return { accountId: account.id, ...rangeEndingAt(account.last_data_date, this.days()) };
  });

  /** True once accounts have loaded and the chosen account has no data yet. */
  protected readonly noData = computed(
    () => this.context.selectedAccount() !== null && this.request() === null,
  );

  private readonly request$ = toObservable(this.request);

  private readonly kpiBlock = toSignal(
    this.request$.pipe(
      switchMap((r) =>
        r ? load(this.api.getKpis(r.accountId, { from: r.from, to: r.to })) : of(LOADING),
      ),
    ),
    { initialValue: LOADING as Block<Kpis> },
  );

  private readonly campaignBlock = toSignal(
    this.request$.pipe(
      switchMap((r) =>
        r ? load(this.api.getCampaigns(r.accountId, { from: r.from, to: r.to })) : of(LOADING),
      ),
    ),
    { initialValue: LOADING as Block<CampaignPage> },
  );

  private readonly alertBlock = toSignal(
    toObservable(this.context.selectedAccountId).pipe(
      switchMap((id) =>
        id
          ? load(
              this.api.getAlerts({
                account_id: [id],
                status: ['open'],
                sort: '-metric_date',
                page_size: 5,
              }),
            )
          : of(LOADING),
      ),
    ),
    { initialValue: LOADING as Block<AlertPage> },
  );

  protected readonly kpiLoading = computed(() => this.kpiBlock().status === 'loading');
  protected readonly kpiError = computed(() => this.kpiBlock().status === 'error');
  protected readonly kpis = computed(() => {
    const list = this.kpiBlock().data?.kpis ?? [];
    return KPI_ORDER.map((key) => list.find((kpi) => kpi.key === key) ?? null);
  });
  protected readonly campaigns = computed(() => this.campaignBlock().data?.items ?? []);
  protected readonly campaignsLoading = computed(() => this.campaignBlock().status === 'loading');
  protected readonly campaignsError = computed(() => this.campaignBlock().status === 'error');
  protected readonly alerts = computed(() => this.alertBlock().data?.items ?? []);
  protected readonly alertsLoading = computed(() => this.alertBlock().status === 'loading');
  protected readonly alertsError = computed(() => this.alertBlock().status === 'error');

  protected readonly labels: Record<(typeof KPI_ORDER)[number], string> = {
    cost: 'Spend',
    clicks: 'Clicks',
    conversions: 'Conversions',
    cpa: 'Cost per conversion',
  };

  protected chooseRange(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { range: value },
      queryParamsHandling: 'merge',
    });
  }
}
