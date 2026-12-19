import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { AlertFilters } from './alert-filters';

const ACCOUNTS = [
  { id: 'id-a', name: 'Alpha', last_data_date: '2026-02-14' },
  { id: 'id-b', name: 'Beta', last_data_date: '2026-02-14' },
];

async function setup(url = '/alerts') {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([{ path: 'alerts', component: AlertFilters, data: { allowAll: true } }]),
    ],
  });
  const harness = await RouterTestingHarness.create(url);
  TestBed.inject(AccountContext).load();
  TestBed.inject(HttpTestingController)
    .expectOne((r) => r.url === '/api/v1/accounts')
    .flush({ items: ACCOUNTS, page: 1, page_size: 100, total: 2 });
  harness.detectChanges();
  const root = harness.routeNativeElement as HTMLElement;
  const router = TestBed.inject(Router);
  const control = <T extends HTMLElement>(id: string) =>
    root.querySelector(`[data-testid="${id}"]`) as T;
  const query = () => router.parseUrl(router.url).queryParams;
  const pick = async (id: string, value: string) => {
    const select = control<HTMLSelectElement>(id);
    select.value = value;
    select.dispatchEvent(new Event('change'));
    await harness.fixture.whenStable();
    harness.detectChanges();
  };
  return { harness, root, control, query, pick };
}

describe('AlertFilters', () => {
  it('offers "All accounts" first, with an empty value', async () => {
    const { control } = await setup();
    const options = Array.from(control<HTMLSelectElement>('filter-account').options);
    expect(options.map((o) => o.textContent?.trim())).toEqual(['All accounts', 'Alpha', 'Beta']);
    expect(options[0].value).toBe('');
    expect(control<HTMLSelectElement>('filter-account').value).toBe('');
  });

  it('offers the eight metrics, the severities, the statuses and both sorts', async () => {
    const { control } = await setup();
    const values = (id: string) =>
      Array.from(control<HTMLSelectElement>(id).options).map((o) => o.value);
    expect(values('filter-metric')).toHaveLength(9);
    expect(values('filter-severity')).toEqual(['', 'critical', 'warning', 'info']);
    expect(values('filter-status')).toEqual([
      '',
      'open',
      'acknowledged',
      'dismissed',
      'false_positive',
    ]);
    expect(values('sort-select')).toEqual(['-metric_date', 'severity']);
  });

  it('writes the URL key of each select, and removes it when cleared', async () => {
    const { pick, query } = await setup();
    await pick('filter-severity', 'critical');
    expect(query()['severity']).toBe('critical');
    await pick('filter-status', 'open');
    expect(query()['status']).toBe('open');
    await pick('filter-metric', 'cost');
    expect(query()['metric']).toBe('cost');
    await pick('sort-select', 'severity');
    expect(query()['sort']).toBe('severity');
    await pick('filter-account', 'id-b');
    expect(query()['account']).toBe('id-b');

    await pick('filter-severity', '');
    await pick('filter-status', '');
    await pick('filter-metric', '');
    await pick('sort-select', '-metric_date');
    expect(query()).toEqual({ account: 'id-b' });
  });

  it('writes "all" for All accounts, as the header switcher does', async () => {
    const { pick, query } = await setup('/alerts?account=id-a');
    await pick('filter-account', '');
    expect(query()['account']).toBe('all');
  });

  it('writes the date keys after a pause, and removes them when cleared', async () => {
    const { control, query } = await setup();
    vi.useFakeTimers();
    try {
      const type = async (id: string, value: string, waitMs: number) => {
        const input = control<HTMLInputElement>(id);
        input.value = value;
        input.dispatchEvent(new Event('input'));
        // The pause, then a moment for the navigation it starts.
        await vi.advanceTimersByTimeAsync(waitMs);
      };

      await type('filter-from', '2026-01-01', 100);
      expect(query()['from']).toBeUndefined();
      await vi.advanceTimersByTimeAsync(400);
      expect(query()['from']).toBe('2026-01-01');

      await type('filter-to', '2026-01-31', 400);
      expect(query()['to']).toBe('2026-01-31');
      await type('filter-from', '', 400);
      expect(query()['from']).toBeUndefined();
      expect(query()['to']).toBe('2026-01-31');
    } finally {
      vi.useRealTimers();
    }
  });

  it('shows the values already in the URL and goes back to the first page on change', async () => {
    const { control, query, pick } = await setup(
      '/alerts?severity=warning&status=open&metric=cpa&from=2026-01-01&to=2026-02-01&sort=severity&page=3',
    );
    expect(control<HTMLSelectElement>('filter-severity').value).toBe('warning');
    expect(control<HTMLSelectElement>('filter-status').value).toBe('open');
    expect(control<HTMLSelectElement>('filter-metric').value).toBe('cpa');
    expect(control<HTMLInputElement>('filter-from').value).toBe('2026-01-01');
    expect(control<HTMLInputElement>('filter-to').value).toBe('2026-02-01');
    expect(control<HTMLSelectElement>('sort-select').value).toBe('severity');
    await pick('filter-severity', 'info');
    expect(query()['page']).toBeUndefined();
  });
});
