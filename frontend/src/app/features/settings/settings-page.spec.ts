import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { errorInterceptor } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { SettingsPage } from './settings-page';
import { hasNoEmailRecipients, serverErrors, toForm, toRequest, validate } from './settings-form';

const ACCOUNTS = [{ id: 'acc-1', name: 'Décor Store', last_data_date: '2026-02-14' }];

const SETTINGS = {
  method: 'zscore',
  window_days: 14,
  threshold: 3,
  min_history_days: 7,
  lookback_days: 3,
  conversion_lag_days: 2,
  min_volume: {
    impressions_for_ctr: 500,
    clicks_for_cpc: 20,
    clicks_for_cvr: 30,
    conversions: 2,
    cost: 1,
  },
  zero_conversion: { min_baseline: 3, min_click_share: 0.5 },
  channels: { in_app: true, email: true, email_min_severity: 'warning', email_recipients: [] },
  updated_at: '2026-02-14T10:00:00Z',
};
const HISTORY = {
  items: [
    {
      field: 'threshold',
      old_value: 3,
      new_value: 3.5,
      changed_by: 'sana@example.com',
      changed_at: '2026-02-14T10:00:00Z',
    },
  ],
  page: 1,
  page_size: 25,
  total: 1,
};

async function setup(interceptors = false) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(withInterceptors(interceptors ? [errorInterceptor] : [])),
      provideHttpClientTesting(),
      provideRouter([{ path: 'settings', component: SettingsPage }]),
    ],
  });
  const http = TestBed.inject(HttpTestingController);
  const harness = await RouterTestingHarness.create('/settings');
  TestBed.inject(AccountContext).load();
  http
    .expectOne((r) => r.url === '/api/v1/accounts')
    .flush({ items: ACCOUNTS, page: 1, page_size: 100, total: 1 });
  harness.detectChanges();
  await harness.fixture.whenStable();
  http.expectOne('/api/v1/accounts/acc-1/settings').flush(SETTINGS);
  http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/settings/history').flush(HISTORY);
  harness.detectChanges();
  const root = harness.routeNativeElement as HTMLElement;
  const el = <T extends HTMLElement>(id: string) =>
    root.querySelector(`[data-testid="${CSS.escape(id).replace(/\\/g, '')}"]`) as T | null;
  const type = (id: string, value: string) => {
    const input = el<HTMLInputElement>(id)!;
    input.value = value;
    input.dispatchEvent(new Event('input'));
    harness.detectChanges();
  };
  const save = () => {
    el<HTMLButtonElement>('settings-save')!.click();
    harness.detectChanges();
  };
  return { http, harness, root, el, type, save };
}

describe('settings form rules', () => {
  const ok = () => toForm(SETTINGS as never);

  it('accepts the defaults', () => {
    expect(validate(ok())).toEqual({});
  });

  it('uses the server wording for the threshold range', () => {
    const form = ok();
    form.numbers.threshold = '9';
    expect(validate(form)['threshold']).toBe('Threshold must be between 2.0 and 5.0');
    form.numbers.threshold = '1.9';
    expect(validate(form)['threshold']).toBe('Threshold must be between 2.0 and 5.0');
  });

  it('checks every range, whole numbers and empty boxes', () => {
    const form = ok();
    form.numbers.window_days = '6';
    form.numbers.lookback_days = '15';
    form.numbers.conversion_lag_days = '8';
    form.numbers['min_volume.clicks_for_cvr'] = '-1';
    form.numbers['zero_conversion.min_click_share'] = '1.5';
    form.numbers.min_history_days = '';
    form.numbers['min_volume.impressions_for_ctr'] = '2.5';
    expect(Object.keys(validate(form)).sort()).toEqual(
      [
        'window_days',
        'lookback_days',
        'conversion_lag_days',
        'min_volume.clicks_for_cvr',
        'zero_conversion.min_click_share',
        'min_history_days',
        'min_volume.impressions_for_ctr',
      ].sort(),
    );
  });

  it('rejects a minimum history longer than the window', () => {
    const form = ok();
    form.numbers.min_history_days = '20';
    expect(validate(form)['min_history_days']).toBe(
      'Minimum history cannot be longer than the window',
    );
  });

  it('validates recipients: format and at most ten', () => {
    const form = ok();
    form.recipients = 'meera@example.com, not-an-email';
    expect(validate(form)['channels.email_recipients']).toContain('not-an-email');
    form.recipients = Array.from({ length: 11 }, (_, i) => `u${i}@example.com`).join(',');
    expect(validate(form)['channels.email_recipients']).toContain('at most 10');
  });

  it('warns, without blocking, when email is on and no address is listed', () => {
    const form = ok();
    form.email = true;
    form.recipients = '';
    expect(hasNoEmailRecipients(form)).toBe(true);
    expect(validate(form)).toEqual({}); // still allowed to save
    form.recipients = ' , ';
    expect(hasNoEmailRecipients(form)).toBe(true);
    form.recipients = 'meera@example.com';
    expect(hasNoEmailRecipients(form)).toBe(false);
    form.recipients = '';
    form.email = false;
    expect(hasNoEmailRecipients(form)).toBe(false);
  });

  it('builds the request from the typed text', () => {
    const form = ok();
    form.method = 'mad';
    form.numbers.threshold = '3.5';
    form.recipients = 'a@example.com, b@example.com';
    const body = toRequest(form);
    expect(body.method).toBe('mad');
    expect(body.threshold).toBe(3.5);
    expect(body.channels.email_recipients).toEqual(['a@example.com', 'b@example.com']);
  });

  it('maps API errors onto field paths and folds list items into their list', () => {
    expect(
      serverErrors({
        errors: [
          { field: 'min_volume.clicks_for_cvr', message: 'too small' },
          { field: 'channels.email_recipients.2', message: 'bad address' },
        ],
      }),
    ).toEqual({
      'min_volume.clicks_for_cvr': 'too small',
      'channels.email_recipients': 'bad address',
    });
    expect(serverErrors(null)).toEqual({});
  });
});

describe('SettingsPage', () => {
  it('shows the saved values and the history', async () => {
    const { el } = await setup();
    expect(el<HTMLInputElement>('setting-window')!.value).toBe('14');
    expect(el<HTMLInputElement>('setting-threshold')!.value).toBe('3');
    expect(el('settings-history')!.textContent).toContain('sana@example.com');
  });

  it('does not call the API while a field is out of range, and shows the message', async () => {
    const { http, el, type, save } = await setup();
    type('setting-threshold', '9');
    save();
    http.expectNone((r) => r.method === 'PUT');
    expect(el('field-error-threshold')!.textContent).toContain(
      'Threshold must be between 2.0 and 5.0',
    );
  });

  it('sends the whole object, toasts and reloads the history after saving', async () => {
    const { http, type, save, harness } = await setup();
    const toasts = TestBed.inject(ToastService);
    type('setting-threshold', '3.5');
    save();
    const put = http.expectOne((r) => r.method === 'PUT');
    expect(put.request.body.threshold).toBe(3.5);
    expect(put.request.body.min_volume.cost).toBe(1);
    put.flush({ ...SETTINGS, threshold: 3.5 });
    http.expectOne((r) => r.url.endsWith('/settings/history')).flush(HISTORY);
    harness.detectChanges();
    expect(toasts.toasts()).toEqual([
      expect.objectContaining({ message: 'Settings saved', kind: 'success' }),
    ]);
  });

  it('shows server field errors next to the fields, without a toast', async () => {
    const { http, el, save, harness } = await setup();
    const toasts = TestBed.inject(ToastService);
    save();
    http
      .expectOne((r) => r.method === 'PUT')
      .flush(
        {
          code: 'VALIDATION_FAILED',
          errors: [{ field: 'min_volume.clicks_for_cvr', message: 'Server says no' }],
        },
        { status: 422, statusText: 'Unprocessable Entity' },
      );
    harness.detectChanges();
    expect(el('field-error-min_volume.clicks_for_cvr')!.textContent).toContain('Server says no');
    expect(toasts.toasts()).toEqual([]);
  });

  it('shows one toast when the save fails with a server error', async () => {
    const { http, save } = await setup(true);
    save();
    http
      .expectOne((r) => r.method === 'PUT')
      .flush({ title: 'Server error' }, { status: 500, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Could not save the settings. Try again.']);
  });

  it('shows the server detail of a client error without field errors as the one toast', async () => {
    const { http, save } = await setup(true);
    save();
    http
      .expectOne((r) => r.method === 'PUT')
      .flush({ detail: 'Settings are locked.' }, { status: 409, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Settings are locked.']);
  });

  it('keeps field errors next to the fields with no toast, even with the interceptor', async () => {
    const { http, el, save, harness } = await setup(true);
    save();
    http
      .expectOne((r) => r.method === 'PUT')
      .flush(
        {
          detail: 'Some fields are not valid.',
          errors: [{ field: 'threshold', message: 'Threshold must be between 2.0 and 5.0' }],
        },
        { status: 422, statusText: 'x' },
      );
    harness.detectChanges();
    expect(el('field-error-threshold')!.textContent).toContain('Threshold must be');
    expect(TestBed.inject(ToastService).toasts()).toEqual([]);
  });

  it('shows the recipient hint and a warning that goes away once an address is typed', async () => {
    const { el, type } = await setup();
    expect(el('setting-email-recipients')!.parentElement!.textContent).toContain(
      'Only these addresses receive email. People linked to this account still get in-app alerts.',
    );
    expect(el('email-recipients-warning')!.textContent).toContain(
      'No one will receive email until you add an address.',
    );
    type('setting-email-recipients', 'meera@example.com');
    expect(el('email-recipients-warning')).toBeNull();
    type('setting-email-recipients', '');
    expect(el('email-recipients-warning')).not.toBeNull();
  });

  it('still saves with the warning showing', async () => {
    const { http, save } = await setup();
    save();
    const put = http.expectOne((r) => r.method === 'PUT');
    put.flush({ ...SETTINGS });
    http.match((r) => r.url.includes('/settings/history'));
  });
});
