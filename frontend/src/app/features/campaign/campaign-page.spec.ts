import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { CampaignPage } from './campaign-page';

const ACCOUNT = { id: 'acc-1', name: 'Décor Store', last_data_date: '2026-02-14' };
const CAMPAIGN = { id: 'c1', account_id: 'acc-1', account_name: 'Décor Store', name: 'Campaign X' };

function seriesBody(withBaseline: boolean) {
  const points = [
    {
      date: '2026-02-13',
      value: 5,
      is_filled: false,
      baseline: withBaseline ? 4 : null,
      band_low: withBaseline ? 2 : null,
      band_high: withBaseline ? 6 : null,
      anomaly: null,
    },
    {
      date: '2026-02-14',
      value: 9,
      is_filled: false,
      baseline: withBaseline ? 4 : null,
      band_low: withBaseline ? 2 : null,
      band_high: withBaseline ? 6 : null,
      anomaly: withBaseline
        ? { alert_id: 'al-1', severity: 'critical', direction: 'spike', z_score: 7 }
        : null,
    },
  ];
  return {
    campaign_id: 'c1',
    metric: 'cost',
    unit: 'count',
    currency_code: 'USD',
    settings: { method: 'zscore', window_days: 14, threshold: 3 },
    points,
  };
}

async function setup(url: string, withBaseline = true, campaign: object = CAMPAIGN) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([{ path: 'campaigns/:id', component: CampaignPage }]),
    ],
  });
  const http = TestBed.inject(HttpTestingController);
  const harness = await RouterTestingHarness.create(url);
  TestBed.inject(AccountContext).load();
  http
    .expectOne((r) => r.url === '/api/v1/accounts')
    .flush({ items: [ACCOUNT], page: 1, page_size: 100, total: 1 });
  http.expectOne('/api/v1/campaigns/c1').flush(campaign);
  harness.detectChanges();
  await harness.fixture.whenStable();
  harness.detectChanges();
  const series = http.expectOne((r) => r.url === '/api/v1/campaigns/c1/series');
  series.flush(seriesBody(withBaseline));
  harness.detectChanges();
  await harness.fixture.whenStable();
  harness.detectChanges();
  return { http, harness, series, root: harness.routeNativeElement as HTMLElement };
}

describe('CampaignPage', () => {
  it('shows when the campaign is muted, under its name', async () => {
    const { root } = await setup('/campaigns/c1', true, {
      ...CAMPAIGN,
      muted_until: '2026-01-29T10:00:00Z',
      muted_mute_id: 'm1',
    });
    const label = root.querySelector('[data-testid="muted-label"]');
    expect(label?.textContent?.trim()).toBe('Muted until 29 Jan 2026');
    expect(label?.previousElementSibling?.tagName).toBe('H1');
  });

  it('shows no mute label when the campaign is not muted', async () => {
    const { root } = await setup('/campaigns/c1', true, { ...CAMPAIGN, muted_until: null });
    expect(root.querySelector('[data-testid="muted-label"]')).toBeNull();
  });

  it('requests 60 days ending at the last data day, with the cost metric by default', async () => {
    const { series, root } = await setup('/campaigns/c1');
    expect(series.request.params.get('metric')).toBe('cost');
    expect(series.request.params.get('to')).toBe('2026-02-14');
    expect(series.request.params.get('from')).toBe('2025-12-17');
    expect(root.querySelector('[data-testid="campaign-header"]')!.textContent).toContain(
      'Campaign X',
    );
    expect((root.querySelector('[data-testid="metric-select"]') as HTMLSelectElement).value).toBe(
      'cost',
    );
  });

  it('reads the metric from the URL and ignores unknown values', async () => {
    const { series, root } = await setup('/campaigns/c1?metric=ctr');
    expect(series.request.params.get('metric')).toBe('ctr');
    expect((root.querySelector('[data-testid="metric-select"]') as HTMLSelectElement).value).toBe(
      'ctr',
    );
  });

  it('writes the chosen metric to the URL and requests it', async () => {
    const { http, harness, root } = await setup('/campaigns/c1');
    const select = root.querySelector('[data-testid="metric-select"]') as HTMLSelectElement;
    select.value = 'clicks';
    select.dispatchEvent(new Event('change'));
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toContain('metric=clicks');
    const next = http.expectOne(
      (r) => r.url === '/api/v1/campaigns/c1/series' && r.params.get('metric') === 'clicks',
    );
    next.flush(seriesBody(true));
  });

  it('switches between the chart and the table', async () => {
    const { harness, root } = await setup('/campaigns/c1');
    const toggle = root.querySelector('[data-testid="chart-table-toggle"]') as HTMLButtonElement;
    expect(root.querySelector('[data-testid="trend-chart"]')).not.toBeNull();
    expect(root.querySelector('[data-testid="chart-table"]')).toBeNull();
    expect(toggle.getAttribute('aria-pressed')).toBe('false');
    expect(toggle.textContent).toContain('Show as table');

    toggle.click();
    harness.detectChanges();
    expect(root.querySelector('[data-testid="trend-chart"]')).toBeNull();
    expect(root.querySelectorAll('[data-testid="chart-table-row"]').length).toBe(2);
    expect(toggle.getAttribute('aria-pressed')).toBe('true');
    expect(toggle.textContent).toContain('Show as chart');
  });

  it('shows the learning state when no point has a baseline', async () => {
    const { root } = await setup('/campaigns/c1', false);
    expect(root.querySelector('[data-testid="learning-state"]')!.textContent).toContain(
      'Learning normal range — 2 of 7 days',
    );
  });

  it('does not show the learning state when baselines exist', async () => {
    const { root } = await setup('/campaigns/c1');
    expect(root.querySelector('[data-testid="learning-state"]')).toBeNull();
  });

  it('opens the alert when an anomaly marker is chosen', async () => {
    const { harness, root } = await setup('/campaigns/c1');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    (root.querySelector('[data-testid="anomaly-marker"]') as HTMLButtonElement).click();
    harness.detectChanges();
    expect(navigate).toHaveBeenCalledWith(['/alerts', 'al-1']);
  });
});

describe('CampaignPage account context', () => {
  it("selects the campaign's account in the URL without adding a history entry", async () => {
    const { harness } = await setup('/campaigns/c1?account=other');
    await harness.fixture.whenStable();
    expect(TestBed.inject(AccountContext).selectedAccountId()).toBe('acc-1');
    expect(TestBed.inject(Router).url).toContain('account=acc-1');
  });
});

describe('CampaignPage not found', () => {
  it('shows the not-found page when the campaign is missing or belongs to another account', async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([{ path: 'campaigns/:id', component: CampaignPage }]),
      ],
    });
    const http = TestBed.inject(HttpTestingController);
    const harness = await RouterTestingHarness.create('/campaigns/c1');
    http.expectOne('/api/v1/campaigns/c1').flush({}, { status: 404, statusText: 'Not Found' });
    harness.detectChanges();
    const root = harness.routeNativeElement as HTMLElement;
    expect(root.querySelector('[data-testid="not-found"]')).not.toBeNull();
    expect(root.querySelector('[data-testid="campaign-header"]')).toBeNull();
  });
});

describe('the ?mute=1 link from alert emails', () => {
  const MUTED = {
    ...CAMPAIGN,
    muted_until: '2026-01-29T10:00:00Z',
    muted_mute_id: 'm1',
  };

  it('opens the mute dialog for an unmuted campaign and removes mute=1 from the URL', async () => {
    const { root } = await setup('/campaigns/c1?mute=1');
    expect(root.querySelector('[data-testid="mute-flow"]')).not.toBeNull();
    expect(root.querySelector('[data-testid="mute-confirm"]')).not.toBeNull();
    expect(TestBed.inject(Router).url).not.toContain('mute=1');
  });

  it('shows "Muted until" with Change and End mute for a muted campaign, dialog closed', async () => {
    const { root } = await setup('/campaigns/c1?mute=1', true, MUTED);
    expect(root.querySelectorAll('[data-testid="muted-label"]')).toHaveLength(1);
    expect(root.querySelector('[data-testid="muted-label"]')?.textContent).toContain('Muted until');
    expect(root.querySelector('[data-testid="mute-button"]')?.textContent).toContain('Change mute');
    expect(root.querySelector('[data-testid="mute-end"]')).not.toBeNull();
    expect(root.querySelector('[data-testid="mute-confirm"]')).toBeNull();
    expect(TestBed.inject(Router).url).not.toContain('mute=1');
  });

  it('does nothing special without the parameter', async () => {
    const { root } = await setup('/campaigns/c1');
    expect(root.querySelector('[data-testid="mute-flow"]')).toBeNull();
    expect(root.querySelector('[data-testid="mute-button"]')).toBeNull();
  });
});
