import { HttpErrorResponse } from '@angular/common/http';
import { NgTemplateOutlet } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
} from '@angular/core';
import { AccountContext } from '../../core/account-context';
import { ApiClient, type Settings, type SettingsHistoryPage } from '../../core/api/api-client';
import { ownErrorMessage } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { formatDate } from '../../shared/format';
import {
  type FieldErrors,
  type NumberPath,
  type SettingsForm,
  hasNoEmailRecipients,
  serverErrors,
  toForm,
  toRequest,
  validate,
} from './settings-form';

interface NumberField {
  path: NumberPath;
  testId: string;
  label: string;
  step: string;
  hint?: string;
}

const DETECTION: readonly NumberField[] = [
  {
    path: 'window_days',
    testId: 'setting-window',
    label: 'Window (days)',
    step: '1',
    hint: '7 to 56',
  },
  {
    path: 'threshold',
    testId: 'setting-threshold',
    label: 'Threshold',
    step: '0.1',
    hint: '2.0 to 5.0',
  },
  {
    path: 'min_history_days',
    testId: 'setting-min-history',
    label: 'Minimum history (days)',
    step: '1',
    hint: '5 to the window',
  },
  {
    path: 'lookback_days',
    testId: 'setting-lookback',
    label: 'Look-back (days)',
    step: '1',
    hint: '1 to 14',
  },
  {
    path: 'conversion_lag_days',
    testId: 'setting-lag',
    label: 'Conversion lag (days)',
    step: '1',
    hint: '0 to 7',
  },
];
const VOLUME: readonly NumberField[] = [
  {
    path: 'min_volume.impressions_for_ctr',
    testId: 'setting-min-impressions-ctr',
    label: 'Impressions for CTR',
    step: '1',
  },
  {
    path: 'min_volume.clicks_for_cpc',
    testId: 'setting-min-clicks-cpc',
    label: 'Clicks for CPC',
    step: '1',
  },
  {
    path: 'min_volume.clicks_for_cvr',
    testId: 'setting-min-clicks-cvr',
    label: 'Clicks for CVR',
    step: '1',
  },
  {
    path: 'min_volume.conversions',
    testId: 'setting-min-conversions',
    label: 'Conversions',
    step: '0.01',
  },
  {
    path: 'min_volume.cost',
    testId: 'setting-min-cost',
    label: 'Cost (account currency)',
    step: '0.01',
  },
];
const ZERO: readonly NumberField[] = [
  {
    path: 'zero_conversion.min_baseline',
    testId: 'setting-zero-min-baseline',
    label: 'Minimum baseline conversions',
    step: '0.01',
  },
  {
    path: 'zero_conversion.min_click_share',
    testId: 'setting-zero-click-share',
    label: 'Minimum click share',
    step: '0.01',
    hint: '0 to 1',
  },
];

const SEVERITIES = ['info', 'warning', 'critical'] as const;

/** Detection and alert settings of the selected account, with the change history (FR-16). */
@Component({
  selector: 'app-settings-page',
  imports: [NgTemplateOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './settings-page.html',
  styleUrl: './settings-page.css',
})
export class SettingsPage {
  private readonly api = inject(ApiClient);
  private readonly toasts = inject(ToastService);
  private readonly context = inject(AccountContext);

  protected readonly detection = DETECTION;
  protected readonly volume = VOLUME;
  protected readonly zero = ZERO;
  protected readonly severities = SEVERITIES;

  protected readonly status = signal<'loading' | 'ready' | 'error'>('loading');
  protected readonly form = signal<SettingsForm | null>(null);
  protected readonly errors = signal<FieldErrors>({});
  protected readonly noRecipients = computed(() => {
    const form = this.form();
    return form !== null && hasNoEmailRecipients(form);
  });
  protected readonly saving = signal(false);
  protected readonly history = signal<SettingsHistoryPage | null>(null);
  protected readonly historyPage = signal(1);
  protected readonly historyFailed = signal(false);
  protected readonly accountName = computed(() => this.context.selectedAccount()?.name ?? '');
  protected readonly lastPage = computed(() => {
    const page = this.history();
    return page ? Math.max(1, Math.ceil(page.total / page.page_size)) : 1;
  });

  private accountId: string | null = null;

  constructor() {
    this.context.load();
    effect(() => {
      const id = this.context.selectedAccountId();
      if (!id || id === this.accountId) return;
      this.accountId = id;
      this.historyPage.set(1);
      this.load(id);
    });
  }

  protected value(path: NumberPath): string {
    return this.form()?.numbers[path] ?? '';
  }

  protected setNumber(path: NumberPath, event: Event): void {
    const text = (event.target as HTMLInputElement).value;
    this.form.update((f) => (f ? { ...f, numbers: { ...f.numbers, [path]: text } } : f));
  }

  protected setMethod(event: Event): void {
    const method = (event.target as HTMLSelectElement).value === 'mad' ? 'mad' : 'zscore';
    this.form.update((f) => (f ? { ...f, method } : f));
  }

  protected setFlag(key: 'inApp' | 'email', event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    this.form.update((f) => (f ? { ...f, [key]: checked } : f));
  }

  protected setSeverity(event: Event): void {
    const value = (event.target as HTMLSelectElement).value as SettingsForm['emailMinSeverity'];
    this.form.update((f) => (f ? { ...f, emailMinSeverity: value } : f));
  }

  protected setRecipients(event: Event): void {
    const recipients = (event.target as HTMLTextAreaElement).value;
    this.form.update((f) => (f ? { ...f, recipients } : f));
  }

  protected save(): void {
    const form = this.form();
    const id = this.accountId;
    if (!form || !id || this.saving()) return;
    const found = validate(form);
    this.errors.set(found);
    if (Object.keys(found).length > 0) return;
    this.saving.set(true);
    this.api.putSettings(id, toRequest(form)).subscribe({
      next: (saved: Settings) => {
        this.saving.set(false);
        if (id !== this.accountId) return;
        this.form.set(toForm(saved));
        this.toasts.success('Settings saved');
        this.loadHistory(id, 1);
      },
      error: (error: unknown) => {
        this.saving.set(false);
        const mapped = error instanceof HttpErrorResponse ? serverErrors(error.error) : {};
        if (Object.keys(mapped).length > 0) this.errors.set(mapped);
        else this.toasts.show(ownErrorMessage(error, 'Could not save the settings. Try again.'));
      },
    });
  }

  protected goToHistoryPage(page: number): void {
    if (this.accountId) this.loadHistory(this.accountId, page);
  }

  protected when(timestamp: string): string {
    return formatDate(timestamp);
  }

  protected show(value: unknown): string {
    if (Array.isArray(value)) return value.length === 0 ? 'none' : value.join(', ');
    if (value === null || value === undefined) return '—';
    return String(value);
  }

  private load(id: string): void {
    this.status.set('loading');
    this.errors.set({});
    this.history.set(null);
    this.api.getSettings(id).subscribe({
      next: (settings) => {
        if (id !== this.accountId) return;
        this.form.set(toForm(settings));
        this.status.set('ready');
      },
      error: () => {
        if (id === this.accountId) this.status.set('error');
      },
    });
    this.loadHistory(id, 1);
  }

  private loadHistory(id: string, page: number): void {
    this.api.getSettingsHistory(id, page).subscribe({
      next: (result) => {
        if (id !== this.accountId) return;
        this.historyFailed.set(false);
        this.historyPage.set(page);
        this.history.set(result);
      },
      error: () => {
        if (id === this.accountId) this.historyFailed.set(true);
      },
    });
  }
}
