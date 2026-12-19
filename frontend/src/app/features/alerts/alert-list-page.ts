import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import {
  type Observable,
  catchError,
  combineLatest,
  distinctUntilChanged,
  map,
  of,
  startWith,
  switchMap,
} from 'rxjs';
import { ALL_ACCOUNTS, AccountContext } from '../../core/account-context';
import { type AlertPage, type AlertQuery, ApiClient } from '../../core/api/api-client';
import { ownErrorMessage } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { EmptyState } from '../../shared/components/empty-state/empty-state';
import { SeverityBadge } from '../../shared/components/severity-badge/severity-badge';
import { formatDay } from '../../shared/format';
import {
  AlertFilters,
  DEFAULT_SORT,
  METRIC_OPTIONS,
  SEVERITY_OPTIONS,
  SORT_OPTIONS,
  STATUS_OPTIONS,
  statusLabel,
} from './alert-filters';

export const PAGE_SIZE = 25;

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

/** The value if it is one of the allowed options, else undefined. */
function known<T extends string>(
  value: string | null,
  options: readonly { value: string }[],
): T | undefined {
  return value && options.some((o) => o.value === value) ? (value as T) : undefined;
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

@Component({
  selector: 'app-alert-list-page',
  imports: [AlertFilters, SeverityBadge, EmptyState, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alert-list-page.html',
  styleUrl: './alert-list-page.css',
})
export class AlertListPage {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly context = inject(AccountContext);
  private readonly toasts = inject(ToastService);

  protected readonly formatDay = formatDay;
  protected readonly statusLabel = statusLabel;

  private readonly params = toSignal(this.route.queryParamMap, {
    initialValue: this.route.snapshot.queryParamMap,
  });

  protected readonly page = computed(() => {
    const value = Number(this.params().get('page'));
    return Number.isInteger(value) && value >= 1 ? value : 1;
  });

  /** The API query for the filters in the URL; unknown or empty values are left out. */
  private readonly query = computed<AlertQuery>(() => {
    const p = this.params();
    const account = p.get('account');
    const from = p.get('from');
    const to = p.get('to');
    const severity = known<'critical' | 'warning' | 'info'>(p.get('severity'), SEVERITY_OPTIONS);
    const status = known<'open' | 'acknowledged' | 'dismissed' | 'false_positive'>(
      p.get('status'),
      STATUS_OPTIONS,
    );
    const metric = known<NonNullable<AlertQuery['metric']>[number]>(
      p.get('metric'),
      METRIC_OPTIONS,
    );
    const query: AlertQuery = {
      sort: known<'-metric_date' | 'severity'>(p.get('sort'), SORT_OPTIONS) ?? DEFAULT_SORT,
      page: this.page(),
      page_size: PAGE_SIZE,
    };
    if (account && account !== ALL_ACCOUNTS) query.account_id = [account];
    if (severity) query.severity = [severity];
    if (status) query.status = [status];
    if (metric) query.metric = [metric];
    if (from && ISO_DAY.test(from)) query.from = from;
    if (to && ISO_DAY.test(to)) query.to = to;
    return query;
  });

  /** Bumped after a bulk change so the list is fetched again. */
  private readonly reload = signal(0);

  private readonly block = toSignal(
    combineLatest([
      toObservable(this.query).pipe(
        distinctUntilChanged((a, b) => JSON.stringify(a) === JSON.stringify(b)),
      ),
      toObservable(this.reload),
    ]).pipe(switchMap(([query]) => load(this.api.getAlerts(query)))),
    { initialValue: LOADING as Block<AlertPage> },
  );

  protected readonly loading = computed(() => this.block().status === 'loading');
  protected readonly failed = computed(() => this.block().status === 'error');
  protected readonly alerts = computed(() => this.block().data?.items ?? []);
  protected readonly total = computed(() => this.block().data?.total ?? 0);
  protected readonly pageCount = computed(() => Math.max(1, Math.ceil(this.total() / PAGE_SIZE)));

  protected readonly selected = signal<ReadonlySet<string>>(new Set());
  protected readonly bulkBusy = signal(false);
  protected readonly allSelected = computed(
    () => this.alerts().length > 0 && this.alerts().every((a) => this.selected().has(a.id)),
  );

  constructor() {
    // Make the header account switcher agree with the list: no `account` key means all accounts.
    if (!this.route.snapshot.queryParamMap.has('account')) {
      this.context.select('', { replaceUrl: true });
    }
  }

  protected toggle(id: string, checked: boolean): void {
    this.selected.update((current) => {
      const next = new Set(current);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  protected toggleAll(checked: boolean): void {
    this.selected.set(checked ? new Set(this.alerts().map((a) => a.id)) : new Set());
  }

  protected acknowledgeSelected(): void {
    const ids = [...this.selected()];
    if (ids.length === 0 || this.bulkBusy()) return;
    this.bulkBusy.set(true);
    this.api.bulkAlertStatus({ alert_ids: ids, status: 'acknowledged' }).subscribe({
      next: (result) => {
        this.bulkBusy.set(false);
        this.selected.set(new Set());
        if (result.failed.length > 0) {
          this.toasts.show(
            `${result.updated.length} acknowledged, ${result.failed.length} could not be changed.`,
          );
        }
        this.reload.update((n) => n + 1);
      },
      error: (error: unknown) => {
        this.bulkBusy.set(false);
        this.toasts.show(
          ownErrorMessage(error, 'Could not acknowledge the selected alerts. Try again.'),
        );
      },
    });
  }

  protected goTo(page: number): void {
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { page: page <= 1 ? null : page },
      queryParamsHandling: 'merge',
    });
  }
}
