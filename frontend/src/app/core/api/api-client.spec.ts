import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ERROR_IS_HANDLED, NOT_FOUND_IS_HANDLED } from '../error-interceptor';
import { ApiClient } from './api-client';

describe('ApiClient', () => {
  let client: ApiClient;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    client = TestBed.inject(ApiClient);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('lists accounts', () => {
    client.getAccounts().subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/accounts');
    expect(req.request.method).toBe('GET');
    expect(req.request.params.get('page_size')).toBe('100');
    req.flush({ items: [], page: 1, page_size: 100, total: 0 });
  });

  it('gets one account', () => {
    client.getAccount('a1').subscribe();
    http.expectOne('/api/v1/accounts/a1').flush({});
  });

  it('gets KPIs with the date range', () => {
    client.getKpis('a1', { from: '2026-01-01', to: '2026-01-31' }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/accounts/a1/kpis');
    expect(req.request.params.get('from')).toBe('2026-01-01');
    expect(req.request.params.get('to')).toBe('2026-01-31');
    req.flush({});
  });

  it('omits date parameters that are not given', () => {
    client.getKpis('a1', {}).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/accounts/a1/kpis');
    expect(req.request.params.keys()).toEqual([]);
    req.flush({});
  });

  it('lists campaigns with the date range', () => {
    client.getCampaigns('a1', { from: '2026-02-01' }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/accounts/a1/campaigns');
    expect(req.request.params.get('from')).toBe('2026-02-01');
    expect(req.request.params.has('to')).toBe(false);
    req.flush({ items: [], page: 1, page_size: 100, total: 0 });
  });

  it('gets one campaign', () => {
    client.getCampaign('c1').subscribe();
    http.expectOne('/api/v1/campaigns/c1').flush({});
  });

  it('gets a series with metric and range', () => {
    client.getSeries('c1', 'clicks', { from: '2026-03-01', to: '2026-03-31' }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/campaigns/c1/series');
    expect(req.request.params.get('metric')).toBe('clicks');
    expect(req.request.params.get('from')).toBe('2026-03-01');
    expect(req.request.params.get('to')).toBe('2026-03-31');
    req.flush({});
  });

  it('lists alerts with repeated query parameters', () => {
    client.getAlerts({ account_id: ['a1', 'a2'], severity: ['critical'], page: 2 }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/alerts');
    expect(req.request.params.getAll('account_id')).toEqual(['a1', 'a2']);
    expect(req.request.params.getAll('severity')).toEqual(['critical']);
    expect(req.request.params.get('page')).toBe('2');
    req.flush({ items: [], page: 2, page_size: 20, total: 0 });
  });

  it('gets one alert', () => {
    client.getAlert('x1').subscribe();
    http.expectOne('/api/v1/alerts/x1').flush({});
  });

  it('marks the alert and campaign detail requests as handling 404 themselves', () => {
    client.getAlert('x1').subscribe();
    client.getCampaign('c1').subscribe();
    client.getAccount('a1').subscribe();
    const handled = (url: string) => http.expectOne(url).request.context.get(NOT_FOUND_IS_HANDLED);
    expect(handled('/api/v1/alerts/x1')).toBe(true);
    expect(handled('/api/v1/campaigns/c1')).toBe(true);
    expect(handled('/api/v1/accounts/a1')).toBe(false);
  });

  it('marks the requests whose caller shows its own error, and only those', () => {
    const own = (url: string, method: string) =>
      http
        .expectOne((r) => r.url === url && r.method === method)
        .request.context.get(ERROR_IS_HANDLED);
    client.putSettings('a1', {} as never).subscribe({ error: () => undefined });
    client.changeAlertStatus('x1', { status: 'acknowledged' } as never).subscribe();
    client.bulkAlertStatus({ alert_ids: [], status: 'acknowledged' } as never).subscribe();
    client.muteCampaign('c1', 1).subscribe();
    client.endMute('c1', 'm1').subscribe();
    client.getAlerts().subscribe();
    client.getSettings('a1').subscribe();
    expect(own('/api/v1/accounts/a1/settings', 'PUT')).toBe(true);
    expect(own('/api/v1/alerts/x1', 'PATCH')).toBe(true);
    expect(own('/api/v1/alerts/bulk-status', 'POST')).toBe(true);
    expect(own('/api/v1/campaigns/c1/mutes', 'POST')).toBe(true);
    expect(own('/api/v1/campaigns/c1/mutes/m1', 'DELETE')).toBe(true);
    expect(own('/api/v1/alerts', 'GET')).toBe(false);
    expect(own('/api/v1/accounts/a1/settings', 'GET')).toBe(false);
  });
});
