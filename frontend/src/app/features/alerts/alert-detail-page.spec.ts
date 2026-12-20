import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AlertDetailPage, deliveryRows } from './alert-detail-page';

const ID = '5d2b0000-0000-4000-8000-000000000001';

const DETAIL = {
  id: ID,
  account: { id: 'acc-1', name: 'Décor Store' },
  campaign: { id: 'c1', name: 'Campaign X' },
  metric_date: '2026-01-25',
  severity: 'critical',
  status: 'open',
  headline: 'Spend is 3.2× the 14-day average for Campaign X (₹12,400 vs ₹3,880).',
  anomaly_count: 1,
  is_muted: false,
  created_at: '2026-01-26T01:05:12Z',
  what_to_check: 'Check for recent budget or bid changes.',
  anomalies: [
    {
      metric: 'cost',
      direction: 'spike',
      rule: 'zscore',
      method: 'zscore',
      observed: 12400,
      observed_display: '₹12,400',
      baseline: 3880,
      baseline_display: '₹3,880',
      spread: 420,
      spread_effective: 420,
      z_score: 20.29,
      ratio: 3.2,
      threshold: 3,
      window_start: '2026-01-11',
      window_end: '2026-01-24',
      baseline_days: 14,
      severity: 'critical',
      status: 'active',
    },
    {
      metric: 'clicks',
      direction: 'drop',
      rule: 'zscore',
      method: 'mad',
      observed: 40,
      observed_display: '40',
      baseline: 100,
      baseline_display: '100',
      spread: 5,
      spread_effective: 5,
      z_score: -12,
      ratio: 0.4,
      threshold: 3,
      window_start: '2026-01-11',
      window_end: '2026-01-24',
      baseline_days: 14,
      severity: 'warning',
      status: 'retracted',
    },
  ],
  events: [
    {
      type: 'created',
      at: '2026-01-26T01:05:12Z',
      user: null,
      from_value: null,
      to_value: 'critical',
      note: null,
    },
    {
      type: 'status_changed',
      at: '2026-01-26T09:00:00Z',
      user: 'm***@example.com',
      from_value: 'open',
      to_value: 'acknowledged',
      note: 'Budget typo fixed',
    },
  ],
  notifications: [],
};

const SERIES = {
  campaign_id: 'c1',
  metric: 'cost',
  unit: 'currency',
  currency_code: 'INR',
  settings: { method: 'zscore', window_days: 14, threshold: 3 },
  points: [],
};

async function setup(url = `/alerts/${ID}`) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([{ path: 'alerts/:id', component: AlertDetailPage }]),
    ],
  });
  const http = TestBed.inject(HttpTestingController);
  const harness = await RouterTestingHarness.create(url);
  const settle = async () => {
    await harness.fixture.whenStable();
    harness.detectChanges();
  };
  return { http, harness, settle, router: TestBed.inject(Router) };
}

const CAMPAIGN = {
  id: 'c1',
  account_id: 'acc-1',
  account_name: 'Décor Store',
  currency_code: 'INR',
};

/** Answers the campaign lookup that gives the currency for money amounts. */
function answerCampaign(http: HttpTestingController) {
  http.expectOne('/api/v1/campaigns/c1').flush(CAMPAIGN);
}

const el = (root: HTMLElement, id: string) => root.querySelector(`[data-testid="${id}"]`)!;

describe('AlertDetailPage', () => {
  it('loads the alert named in the URL (deep link) and its chart data', async () => {
    const { http, harness, settle } = await setup();
    http.expectOne(`/api/v1/alerts/${ID}`).flush(DETAIL);
    await settle();
    const root = harness.routeNativeElement as HTMLElement;
    expect(el(root, 'alert-headline').textContent).toContain('Campaign X');
    expect(el(root, 'alert-severity').textContent).toContain('Critical');
    expect(el(root, 'alert-status').textContent).toContain('Open');
    expect(el(root, 'alert-what-to-check').textContent).toContain('budget or bid');

    const series = http.expectOne((r) => r.url === '/api/v1/campaigns/c1/series');
    expect(series.request.params.get('metric')).toBe('cost');
    // 60 days ending 7 days after the alert day (25 Jan → 1 Feb)
    expect(series.request.params.get('to')).toBe('2026-02-01');
    expect(series.request.params.get('from')).toBe('2025-12-04');
  });

  it('renders every field of every anomaly', async () => {
    const { http, harness, settle } = await setup();
    http.expectOne(`/api/v1/alerts/${ID}`).flush(DETAIL);
    await settle();
    answerCampaign(http);
    await settle();
    const root = harness.routeNativeElement as HTMLElement;
    const rows = Array.from(root.querySelectorAll('[data-testid="alert-anomaly-row"]'));
    expect(rows.map((r) => r.getAttribute('data-metric'))).toEqual(['cost', 'clicks']);

    const cells = (row: Element) =>
      Array.from(row.querySelectorAll('th, td')).map((c) =>
        c.textContent!.replace(/\s+/g, ' ').trim(),
      );
    expect(cells(rows[0])).toEqual([
      'Spend',
      'spike',
      '₹12,400',
      '₹3,880',
      '₹420',
      '3.2× (+220%)',
      '20.3',
      '11 Jan 2026 – 24 Jan 2026',
      '14',
      'zscore',
      '▲ Critical',
    ]);
    expect(cells(rows[1])).toEqual([
      'Clicks (retracted)',
      'drop',
      '40',
      '100',
      '5',
      '0.4× (−60%)',
      '-12.0',
      '11 Jan 2026 – 24 Jan 2026',
      '14',
      'mad',
      '● Warning',
    ]);
  });

  it('shows the spread the z-score used, with the raw spread in a tooltip when it differs', async () => {
    const { http, harness, settle } = await setup();
    const floored = {
      ...DETAIL,
      anomalies: [
        { ...DETAIL.anomalies[0], spread: 100, spread_effective: 420 },
        DETAIL.anomalies[1],
      ],
    };
    http.expectOne(`/api/v1/alerts/${ID}`).flush(floored);
    await settle();
    answerCampaign(http);
    await settle();
    const root = harness.routeNativeElement as HTMLElement;
    expect(root.querySelector('thead')!.textContent).toContain('Spread');
    const rows = root.querySelectorAll('[data-testid="alert-anomaly-row"]');
    const first = rows[0].querySelector('td:nth-of-type(4) span')!;
    expect(first.textContent!.trim()).toBe('₹420');
    expect(first.getAttribute('title')).toBe('Raw spread: ₹100');
    const second = rows[1].querySelector('td:nth-of-type(4) span')!;
    expect(second.getAttribute('title')).toBeNull();
  });

  it("shows the alert's account in the header switcher and the URL", async () => {
    const { http, settle, router } = await setup();
    http.expectOne(`/api/v1/alerts/${ID}`).flush(DETAIL);
    await settle();
    expect(router.parseUrl(router.url).queryParams['account']).toBe('acc-1');
  });

  it('shows "—" for the change when the usual value was zero', async () => {
    const { http, harness, settle } = await setup();
    const zero = { ...DETAIL, anomalies: [{ ...DETAIL.anomalies[0], ratio: null }] };
    http.expectOne(`/api/v1/alerts/${ID}`).flush(zero);
    await settle();
    const row = (harness.routeNativeElement as HTMLElement).querySelector(
      '[data-testid="alert-anomaly-row"]',
    )!;
    expect(row.textContent).toContain('—');
  });

  it('lists the events, oldest first as the API gives them', async () => {
    const { http, harness, settle } = await setup();
    http.expectOne(`/api/v1/alerts/${ID}`).flush(DETAIL);
    await settle();
    const items = Array.from(
      (harness.routeNativeElement as HTMLElement).querySelectorAll(
        '[data-testid="alert-events"] li',
      ),
    ).map((li) => li.textContent!.replace(/\s+/g, ' ').trim());
    expect(items).toHaveLength(2);
    expect(items[0]).toContain('Created');
    expect(items[0]).toContain('26 Jan 2026, 01:05 UTC');
    expect(items[0]).toContain('(critical)');
    expect(items[1]).toContain('Status changed');
    expect(items[1]).toContain('m***@example.com');
    expect(items[1]).toContain('open → acknowledged');
    expect(items[1]).toContain('Budget typo fixed');
    // Words are separated: user, transition and note never run together.
    expect(items[1]).toContain('by m***@example.com (open → acknowledged) “Budget typo fixed”');
  });

  it('renders the chart region once the series arrives', async () => {
    const { http, harness, settle } = await setup();
    http.expectOne(`/api/v1/alerts/${ID}`).flush(DETAIL);
    await settle();
    http.expectOne((r) => r.url === '/api/v1/campaigns/c1/series').flush(SERIES);
    await settle();
    const chart = el(harness.routeNativeElement as HTMLElement, 'alert-chart');
    expect(chart.querySelector('[data-testid="trend-chart"]')).not.toBeNull();
  });

  it('charts the most severe active anomaly, breaking ties by the spec order', async () => {
    const { http, settle } = await setup();
    const other = (metric: string, severity: string, status = 'active') => ({
      ...DETAIL.anomalies[0],
      metric,
      severity,
      status,
    });
    http.expectOne(`/api/v1/alerts/${ID}`).flush({
      ...DETAIL,
      anomalies: [
        other('impressions', 'critical'),
        other('clicks', 'critical'),
        other('cost', 'warning'),
        other('cpa', 'critical', 'retracted'),
      ],
    });
    await settle();
    const series = http.expectOne((r) => r.url === '/api/v1/campaigns/c1/series');
    expect(series.request.params.get('metric')).toBe('clicks');
  });

  it("shows the not-found page when the alert does not exist or is not the user's", async () => {
    const { http, harness, settle } = await setup();
    http
      .expectOne(`/api/v1/alerts/${ID}`)
      .flush({ title: 'Not found' }, { status: 404, statusText: 'Not Found' });
    await settle();
    const root = harness.routeNativeElement as HTMLElement;
    expect(root.querySelector('[data-testid="not-found"]')!.textContent).toContain(
      "We couldn't find that page",
    );
    expect(root.querySelector('[data-testid="alert-headline"]')).toBeNull();
  });

  it('says so when the alert cannot be loaded', async () => {
    const { http, harness, settle } = await setup();
    http
      .expectOne(`/api/v1/alerts/${ID}`)
      .flush({ title: 'Server error' }, { status: 500, statusText: 'Server Error' });
    await settle();
    const root = harness.routeNativeElement as HTMLElement;
    expect(root.querySelector('[role="alert"]')!.textContent).toContain('Could not load');
    expect(root.querySelector('[data-testid="not-found"]')).toBeNull();
    expect(root.querySelector('[data-testid="alert-headline"]')).toBeNull();
  });
});

describe('deliveryRows', () => {
  const email = (status: string, recipient = 'm***@example.com', severity = 'critical') => ({
    channel: 'email',
    recipient,
    status,
    severity,
  });
  const inApp = (status: string, recipient = 'u***@example.com', severity = 'critical') => ({
    channel: 'in_app',
    recipient,
    status,
    severity,
  });

  it('always names both channels', () => {
    expect(deliveryRows([]).map((r) => r.text)).toEqual(['In-app: not sent', 'Email not sent']);
  });

  it('reports sent mail and in-app notifications', () => {
    const rows = deliveryRows([inApp('sent'), inApp('sent'), email('sent')]);
    expect(rows[0].text).toBe('In-app: sent to 2 people');
    expect(rows[1]).toEqual({
      channel: 'email',
      text: 'Email sent to m***@example.com',
      state: 'ok',
    });
  });

  it('says "Email not delivered" for a failed email while in-app still shows', () => {
    const rows = deliveryRows([inApp('sent'), email('failed')]);
    expect(rows[0].state).toBe('ok');
    expect(rows[1]).toEqual({ channel: 'email', text: 'Email not delivered', state: 'failed' });
  });

  it('names who missed it when only some recipients failed', () => {
    const rows = deliveryRows([email('sent', 'a***@x.com'), email('failed', 'b***@x.com')]);
    expect(rows[1].text).toBe('Email not delivered to 1 recipient (b***@x.com)');
  });

  it('explains a muted campaign', () => {
    const rows = deliveryRows([inApp('skipped_muted'), email('skipped_muted')]);
    expect(rows.map((r) => r.text)).toEqual([
      'In-app: not sent (campaign muted)',
      'Email not sent (campaign muted)',
    ]);
  });

  it('counts people and recipients once after a severity update', () => {
    // 3 people were told at warning and again at critical; one address got both emails.
    const people = ['a***@x.com', 'b***@x.com', 'c***@x.com'];
    const rows = deliveryRows([
      ...people.map((p) => inApp('sent', p, 'warning')),
      ...people.map((p) => inApp('sent', p, 'critical')),
      email('sent', 'm***@example.com', 'warning'),
      email('sent', 'm***@example.com', 'critical'),
    ]);
    expect(rows[0].text).toBe('In-app: sent to 3 people');
    expect(rows[1]).toEqual({
      channel: 'email',
      text: 'Email sent to m***@example.com (alert + 1 update)',
      state: 'ok',
    });
  });

  it('says how many updates when severity rose twice', () => {
    const rows = deliveryRows([
      email('sent', 'm***@example.com', 'info'),
      email('sent', 'm***@example.com', 'warning'),
      email('sent', 'm***@example.com', 'critical'),
    ]);
    expect(rows[1].text).toBe('Email sent to m***@example.com (alert + 2 updates)');
  });

  it('lists a failed recipient once even when both the alert and its update failed', () => {
    const rows = deliveryRows([
      email('sent', 'a***@x.com', 'warning'),
      email('failed', 'b***@x.com', 'warning'),
      email('failed', 'b***@x.com', 'critical'),
    ]);
    expect(rows[1].text).toBe('Email not delivered to 1 recipient (b***@x.com)');
  });
});
