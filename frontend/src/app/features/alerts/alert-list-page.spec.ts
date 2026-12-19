import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { errorInterceptor } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { AlertListPage } from './alert-list-page';

const ACCOUNTS = [{ id: 'acc-1', name: 'Décor Store', last_data_date: '2026-02-14' }];

function item(n: number, severity = 'critical', status = 'open') {
  return {
    id: `al-${n}`,
    account: { id: 'acc-1', name: 'Décor Store' },
    campaign: { id: 'c1', name: 'Campaign X' },
    metric_date: '2026-01-25',
    severity,
    status,
    headline: `Headline ${n}`,
    anomaly_count: 1,
    is_muted: false,
    created_at: '2026-01-26T01:00:00Z',
  };
}

async function setup(url = '/alerts', interceptors = false) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(withInterceptors(interceptors ? [errorInterceptor] : [])),
      provideHttpClientTesting(),
      provideRouter([
        { path: 'alerts', component: AlertListPage, data: { allowAll: true } },
        { path: 'alerts/:id', component: AlertListPage },
      ]),
    ],
  });
  const http = TestBed.inject(HttpTestingController);
  const harness = await RouterTestingHarness.create(url);
  TestBed.inject(AccountContext).load();
  http
    .expectOne((r) => r.url === '/api/v1/accounts')
    .flush({ items: ACCOUNTS, page: 1, page_size: 100, total: 1 });
  harness.detectChanges();
  await harness.fixture.whenStable();
  harness.detectChanges();
  const root = harness.routeNativeElement as HTMLElement;
  const request = () => http.expectOne((r) => r.url === '/api/v1/alerts');
  const settle = async () => {
    await harness.fixture.whenStable();
    harness.detectChanges();
  };
  return { http, harness, root, request, settle, router: TestBed.inject(Router) };
}

const text = (root: HTMLElement, id: string) =>
  root.querySelector(`[data-testid="${id}"]`)!.textContent!.replace(/\s+/g, ' ').trim();

describe('AlertListPage', () => {
  it('asks for the newest alerts of all accounts, 25 at a time, by default', async () => {
    const { request } = await setup();
    const { params } = request().request;
    expect(params.get('sort')).toBe('-metric_date');
    expect(params.get('page')).toBe('1');
    expect(params.get('page_size')).toBe('25');
    for (const key of ['account_id', 'severity', 'status', 'metric', 'from', 'to']) {
      expect(params.has(key)).toBe(false);
    }
  });

  it('sends the filters found in the URL', async () => {
    const { request } = await setup(
      '/alerts?account=acc-1&severity=critical&status=open&metric=cost&from=2026-01-01&to=2026-01-31&sort=severity&page=2',
    );
    const { params } = request().request;
    expect(params.getAll('account_id')).toEqual(['acc-1']);
    expect(params.getAll('severity')).toEqual(['critical']);
    expect(params.getAll('status')).toEqual(['open']);
    expect(params.getAll('metric')).toEqual(['cost']);
    expect(params.get('from')).toBe('2026-01-01');
    expect(params.get('to')).toBe('2026-01-31');
    expect(params.get('sort')).toBe('severity');
    expect(params.get('page')).toBe('2');
  });

  it('ignores unknown filter values and treats account=all as all accounts', async () => {
    const { request } = await setup(
      '/alerts?account=all&severity=nope&status=retracted&metric=zzz&from=yesterday&sort=bad&page=-4',
    );
    const { params } = request().request;
    expect(params.has('account_id')).toBe(false);
    expect(params.has('severity')).toBe(false);
    expect(params.has('status')).toBe(false);
    expect(params.has('metric')).toBe(false);
    expect(params.has('from')).toBe(false);
    expect(params.get('sort')).toBe('-metric_date');
    expect(params.get('page')).toBe('1');
  });

  it('puts all accounts in the URL when no account is given', async () => {
    const { request, router } = await setup('/alerts?severity=info');
    request().flush({ items: [], page: 1, page_size: 25, total: 0 });
    expect(router.parseUrl(router.url).queryParams).toEqual({ severity: 'info', account: 'all' });
  });

  it('shows a row per alert with its severity, status and a link to the detail', async () => {
    const { request, settle, root } = await setup();
    request().flush({
      items: [item(1, 'critical', 'open'), item(2, 'warning', 'false_positive')],
      page: 1,
      page_size: 25,
      total: 2,
    });
    await settle();
    const rows = Array.from(root.querySelectorAll('[data-testid="alert-row"]'));
    expect(rows.map((r) => r.getAttribute('data-severity'))).toEqual(['critical', 'warning']);
    expect(rows.map((r) => r.getAttribute('data-status'))).toEqual(['open', 'false_positive']);
    expect(rows[0].textContent).toContain('25 Jan 2026');
    expect(rows[0].textContent).toContain('Décor Store');
    expect(rows[0].textContent).toContain('Campaign X');
    expect(rows[1].textContent).toContain('False positive');
    const link = rows[0].querySelector('[data-testid="alert-link"]') as HTMLAnchorElement;
    expect(link.getAttribute('href')).toBe('/alerts/al-1');
    expect(link.textContent).toContain('Headline 1');
  });

  it('shows a message when nothing matches', async () => {
    const { request, settle, root } = await setup();
    request().flush({ items: [], page: 1, page_size: 25, total: 0 });
    await settle();
    expect(root.querySelector('[data-testid="empty-state"]')).not.toBeNull();
    expect(text(root, 'page-info')).toBe('Page 1 of 1');
  });

  it('pages with Previous and Next, keeping the other filters', async () => {
    const { request, settle, root, router } = await setup('/alerts?severity=critical');
    request().flush({ items: [item(1)], page: 1, page_size: 25, total: 60 });
    await settle();
    const prev = () => root.querySelector('[data-testid="page-prev"]') as HTMLButtonElement;
    const next = () => root.querySelector('[data-testid="page-next"]') as HTMLButtonElement;
    expect(text(root, 'page-info')).toBe('Page 1 of 3');
    expect(prev().disabled).toBe(true);
    expect(next().disabled).toBe(false);

    next().click();
    await settle();
    const second = request();
    expect(second.request.params.get('page')).toBe('2');
    expect(second.request.params.getAll('severity')).toEqual(['critical']);
    second.flush({ items: [item(26)], page: 2, page_size: 25, total: 60 });
    await settle();
    expect(text(root, 'page-info')).toBe('Page 2 of 3');
    expect(prev().disabled).toBe(false);

    next().click();
    await settle();
    request().flush({ items: [item(51)], page: 3, page_size: 25, total: 60 });
    await settle();
    expect(text(root, 'page-info')).toBe('Page 3 of 3');
    expect(next().disabled).toBe(true);

    prev().click();
    await settle();
    request().flush({ items: [item(26)], page: 2, page_size: 25, total: 60 });
    await settle();
    expect(router.parseUrl(router.url).queryParams['page']).toBe('2');
    expect(text(root, 'page-info')).toBe('Page 2 of 3');
  });

  it('says so when the alerts cannot be loaded', async () => {
    const { request, settle, root } = await setup();
    request().flush('boom', { status: 500, statusText: 'Server Error' });
    await settle();
    expect(root.querySelector('[role="alert"]')!.textContent).toContain('Could not load');
  });

  it('acknowledges the selected alerts in one request and reloads the list', async () => {
    const { http, root, request, settle } = await setup();
    request().flush({
      items: [item(1), item(2)],
      page: 1,
      page_size: 25,
      total: 2,
    });
    await settle();
    const button = root.querySelector<HTMLButtonElement>('[data-testid="bulk-acknowledge"]')!;
    expect(button.disabled).toBe(true);

    root.querySelectorAll<HTMLInputElement>('[data-testid="alert-select"]')[1].click();
    await settle();
    expect(button.disabled).toBe(false);
    button.click();

    const bulk = http.expectOne('/api/v1/alerts/bulk-status');
    expect(bulk.request.method).toBe('POST');
    expect(bulk.request.body).toEqual({ alert_ids: ['al-2'], status: 'acknowledged' });
    bulk.flush({ updated: ['al-2'], failed: [] });
    await settle();

    request().flush({ items: [item(1)], page: 1, page_size: 25, total: 1 });
    await settle();
    expect(root.querySelectorAll('[data-testid="alert-select"]').length).toBe(1);
    expect(button.disabled).toBe(true);
  });

  it('selects every alert on the page from the header checkbox', async () => {
    const { root, request, settle } = await setup();
    request().flush({ items: [item(1), item(2)], page: 1, page_size: 25, total: 2 });
    await settle();
    root.querySelector<HTMLInputElement>('[data-testid="alert-select-all"]')!.click();
    await settle();
    const boxes = Array.from(
      root.querySelectorAll<HTMLInputElement>('[data-testid="alert-select"]'),
    );
    expect(boxes.every((box) => box.checked)).toBe(true);
    expect(root.querySelector('[data-testid="bulk-acknowledge"]')!.textContent).toContain('(2)');
  });
});

describe('AlertListPage bulk failure (with the error interceptor)', () => {
  it('shows one toast when acknowledging fails', async () => {
    const { http, root, request, settle } = await setup('/alerts', true);
    request().flush({ items: [item(1)], page: 1, page_size: 25, total: 1 });
    await settle();
    root.querySelector<HTMLInputElement>('[data-testid="alert-select"]')!.click();
    await settle();
    root.querySelector<HTMLButtonElement>('[data-testid="bulk-acknowledge"]')!.click();
    http
      .expectOne('/api/v1/alerts/bulk-status')
      .flush({ title: 'Server error' }, { status: 500, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Could not acknowledge the selected alerts. Try again.']);
  });

  it('shows the server detail of a client error as the one toast', async () => {
    const { http, root, request, settle } = await setup('/alerts', true);
    request().flush({ items: [item(1)], page: 1, page_size: 25, total: 1 });
    await settle();
    root.querySelector<HTMLInputElement>('[data-testid="alert-select"]')!.click();
    await settle();
    root.querySelector<HTMLButtonElement>('[data-testid="bulk-acknowledge"]')!.click();
    http
      .expectOne('/api/v1/alerts/bulk-status')
      .flush({ detail: 'Select at most 100 alerts.' }, { status: 422, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Select at most 100 alerts.']);
  });
});
