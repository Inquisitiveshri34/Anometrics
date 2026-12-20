import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { Subject, debounceTime } from 'rxjs';
import { ALL_ACCOUNTS, AccountContext } from '../../core/account-context';
import { METRICS } from '../../shared/metrics';

export interface Option {
  value: string;
  label: string;
}

export const SEVERITY_OPTIONS: readonly Option[] = [
  { value: '', label: 'All severities' },
  { value: 'critical', label: 'Critical' },
  { value: 'warning', label: 'Warning' },
  { value: 'info', label: 'Info' },
];

export const STATUS_OPTIONS: readonly Option[] = [
  { value: '', label: 'All except retracted' },
  { value: 'open', label: 'Open' },
  { value: 'acknowledged', label: 'Acknowledged' },
  { value: 'dismissed', label: 'Dismissed' },
  { value: 'false_positive', label: 'False positive' },
];

export const METRIC_OPTIONS: readonly Option[] = [
  { value: '', label: 'All metrics' },
  ...METRICS.map((m) => ({ value: m.value, label: m.label })),
];

export const DEFAULT_SORT = '-metric_date';
export const SORT_OPTIONS: readonly Option[] = [
  { value: DEFAULT_SORT, label: 'Newest first' },
  { value: 'severity', label: 'Most severe first' },
];

const STATUS_LABELS: Record<string, string> = {
  ...Object.fromEntries(STATUS_OPTIONS.filter((o) => o.value).map((o) => [o.value, o.label])),
  retracted: 'Retracted',
};

/** Plain-language name of an alert status, e.g. `false_positive` → `False positive`. */
export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

const DATE_DEBOUNCE_MS = 300;

/** The alert filters. Every control reads and writes one key of the URL query string. */
@Component({
  selector: 'app-alert-filters',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alert-filters.html',
  styles: `
    .filters {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-3) var(--space-4);
      margin-block: var(--space-4);
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: var(--space-1);
    }
    /* Fixed widths: the account list arrives late and must not resize the controls. */
    .field select,
    .field input {
      box-sizing: border-box;
      width: 9.5rem;
    }
  `,
})
export class AlertFilters {
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  protected readonly context = inject(AccountContext);

  protected readonly severities = SEVERITY_OPTIONS;
  protected readonly statuses = STATUS_OPTIONS;
  protected readonly metrics = METRIC_OPTIONS;
  protected readonly sorts = SORT_OPTIONS;

  private readonly params = toSignal(this.route.queryParamMap, {
    initialValue: this.route.snapshot.queryParamMap,
  });

  protected readonly account = computed(() => {
    const value = this.params().get('account');
    return this.context.accounts().some((a) => a.id === value) ? value! : '';
  });
  protected readonly severity = computed(() => this.params().get('severity') ?? '');
  protected readonly status = computed(() => this.params().get('status') ?? '');
  protected readonly metric = computed(() => this.params().get('metric') ?? '');
  protected readonly from = computed(() => this.params().get('from') ?? '');
  protected readonly to = computed(() => this.params().get('to') ?? '');
  protected readonly sort = computed(() => this.params().get('sort') ?? DEFAULT_SORT);

  private readonly dates = new Subject<{ key: 'from' | 'to'; value: string }>();

  constructor() {
    this.dates
      .pipe(debounceTime(DATE_DEBOUNCE_MS), takeUntilDestroyed(inject(DestroyRef)))
      .subscribe(({ key, value }) => this.write(key, value));
  }

  protected chooseAccount(event: Event): void {
    // "All accounts" is `account=all`, the same value the header account switcher writes.
    this.write('account', this.valueOf(event) || ALL_ACCOUNTS);
  }

  protected choose(key: 'severity' | 'status' | 'metric', event: Event): void {
    this.write(key, this.valueOf(event));
  }

  protected chooseSort(event: Event): void {
    const value = this.valueOf(event);
    this.write('sort', value === DEFAULT_SORT ? '' : value);
  }

  protected typeDate(key: 'from' | 'to', event: Event): void {
    this.dates.next({ key, value: this.valueOf(event) });
  }

  private valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }

  /** Sets one key (an empty value removes it) and goes back to the first page. */
  private write(key: string, value: string): void {
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { [key]: value || null, page: null },
      queryParamsHandling: 'merge',
    });
  }
}
