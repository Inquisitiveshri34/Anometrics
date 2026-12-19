import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { OverviewPage } from './overview-page';

const ACCOUNT = { id: 'acc-1', name: 'Décor Store', last_data_date: '2026-02-14' };

async function setup(url: string) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([{ path: 'overview', component: OverviewPage }]),
    ],
  });
  const http = TestBed.inject(HttpTestingController);
  const harness = await RouterTestingHarness.create(url);
  const context = TestBed.inject(AccountContext);
  context.load();
  http
    .expectOne((r) => r.url === '/api/v1/accounts')
    .flush({ items: [ACCOUNT], page: 1, page_size: 100, total: 1 });
  harness.detectChanges();
  await harness.fixture.whenStable();
  harness.detectChanges();
  return { http, harness };
}

describe('OverviewPage', () => {
  it('requests data for the selected account and a 7-day range ending at its last data day', async () => {
    const { http } = await setup('/overview');
    const kpis = http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/kpis');
    expect(kpis.request.params.get('from')).toBe('2026-02-08');
    expect(kpis.request.params.get('to')).toBe('2026-02-14');
    const campaigns = http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/campaigns');
    expect(campaigns.request.params.get('from')).toBe('2026-02-08');
    const alerts = http.expectOne((r) => r.url === '/api/v1/alerts');
    expect(alerts.request.params.getAll('account_id')).toEqual(['acc-1']);
    expect(alerts.request.params.getAll('status')).toEqual(['open']);
    expect(alerts.request.params.get('page_size')).toBe('5');
    expect(alerts.request.params.get('sort')).toBe('-metric_date');
  });

  it('lists the latest alerts newest day first, in the order the API returns them', async () => {
    const { http, harness } = await setup('/overview');
    http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/kpis').flush({ kpis: [] });
    http
      .expectOne((r) => r.url === '/api/v1/accounts/acc-1/campaigns')
      .flush({ items: [], page: 1, page_size: 100, total: 0 });
    const dates = ['2026-02-09', '2026-02-06', '2026-02-04', '2026-02-02', '2026-01-31'];
    http
      .expectOne((r) => r.url === '/api/v1/alerts')
      .flush({
        items: dates.map((metric_date, i) => ({
          id: `al-${i}`,
          severity: 'warning',
          status: 'open',
          headline: `Headline ${metric_date}`,
          metric_date,
        })),
        page: 1,
        page_size: 5,
        total: 5,
      });
    harness.detectChanges();
    const items = Array.from(
      (harness.routeNativeElement as HTMLElement).querySelectorAll('[data-testid="latest-alert"]'),
    ).map((li) => li.textContent);
    expect(items).toHaveLength(5);
    dates.forEach((date, i) => expect(items[i]).toContain(`Headline ${date}`));
  });

  it('uses the range from the URL', async () => {
    const { http } = await setup('/overview?range=30');
    const kpis = http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/kpis');
    expect(kpis.request.params.get('from')).toBe('2026-01-16');
    expect(kpis.request.params.get('to')).toBe('2026-02-14');
  });

  it('falls back to 7 days for an unknown range', async () => {
    const { http } = await setup('/overview?range=99');
    const kpis = http.expectOne((r) => r.url === '/api/v1/accounts/acc-1/kpis');
    expect(kpis.request.params.get('from')).toBe('2026-02-08');
  });
});
