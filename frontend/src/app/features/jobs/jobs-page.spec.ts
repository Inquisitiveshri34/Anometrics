import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import type { JobRun } from '../../core/api/api-client';
import { JobsPage, emptyChildrenMessage, summarise } from './jobs-page';

function run(over: Partial<JobRun>): JobRun {
  return {
    id: 'r1',
    parent_run_id: null,
    job_type: 'pipeline',
    trigger: 'schedule',
    source: 'dataset',
    account_id: null,
    account_name: null,
    range_start: null,
    range_end: null,
    status: 'succeeded',
    started_at: '2026-12-17T01:00:00Z',
    finished_at: '2026-12-17T01:02:00Z',
    rows_read: 0,
    rows_upserted: 0,
    rows_filled: 0,
    anomalies_created: 2,
    anomalies_retracted: 0,
    alerts_created: 1,
    notifications_sent: 0,
    notifications_failed: 0,
    error_code: null,
    error_message: null,
    details: null,
    ...over,
  };
}

const FAILED = run({
  id: 'r2',
  status: 'failed',
  error_code: 'AUTH_FAILED',
  error_message: 'Google Ads rejected the credentials.',
});
const CHILD = run({
  id: 'c1',
  parent_run_id: 'r1',
  job_type: 'detect',
  account_id: 'a1',
  account_name: 'Acme Store',
});

describe('JobsPage', () => {
  function setup() {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(JobsPage);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const all = (id: string) => [...root.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`)];
    return { fixture, http, root, all };
  }

  it('asks for the latest 30 runs and shows one row per run with its status', () => {
    const { fixture, http, all } = setup();
    const req = http.expectOne((r) => r.url === '/api/v1/job-runs');
    expect(req.request.params.get('page_size')).toBe('30');
    req.flush({ items: [run({}), FAILED], page: 1, page_size: 30, total: 2 });
    fixture.detectChanges();
    expect(all('job-row').map((row) => row.getAttribute('data-status'))).toEqual([
      'succeeded',
      'failed',
    ]);
    expect(all('job-error')[1].textContent).toContain('AUTH_FAILED');
    expect(all('job-error')[1].textContent).toContain('rejected the credentials');
  });

  it('expands a row to show the runs below it, and collapses it again', () => {
    const { fixture, http, all } = setup();
    http
      .expectOne((r) => r.url === '/api/v1/job-runs')
      .flush({ items: [run({})], page: 1, page_size: 30, total: 1 });
    fixture.detectChanges();
    expect(all('job-child-row')).toHaveLength(0);

    all('job-expand')[0].click();
    http.expectOne('/api/v1/job-runs/r1').flush({ ...run({}), children: [CHILD] });
    fixture.detectChanges();
    expect(all('job-expand')[0].getAttribute('aria-expanded')).toBe('true');
    expect(all('job-child-row')).toHaveLength(1);
    expect(all('job-child-row')[0].textContent).toContain('Acme Store');

    all('job-expand')[0].click();
    fixture.detectChanges();
    expect(all('job-child-row')).toHaveLength(0);
    expect(all('job-expand')[0].getAttribute('aria-expanded')).toBe('false');
  });

  it('says a failed run with nothing below it failed before reaching any account', () => {
    const { fixture, http, all } = setup();
    http
      .expectOne((r) => r.url === '/api/v1/job-runs')
      .flush({ items: [FAILED, run({ id: 'r3' })], page: 1, page_size: 30, total: 2 });
    fixture.detectChanges();

    all('job-expand')[0].click();
    http.expectOne('/api/v1/job-runs/r2').flush({ ...FAILED, children: [] });
    all('job-expand')[1].click();
    http.expectOne('/api/v1/job-runs/r3').flush({ ...run({ id: 'r3' }), children: [] });
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('This run failed before it reached any account.');
    expect(text).toContain('No runs below this one.');
  });

  it('tells the user when the runs cannot be loaded', () => {
    const { fixture, http, root } = setup();
    http
      .expectOne((r) => r.url === '/api/v1/job-runs')
      .flush('boom', { status: 500, statusText: 'Server Error' });
    fixture.detectChanges();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Could not load');
  });
});

describe('emptyChildrenMessage', () => {
  it('only blames the start of the run when it failed', () => {
    expect(emptyChildrenMessage(FAILED)).toBe('This run failed before it reached any account.');
    expect(emptyChildrenMessage(run({ status: 'succeeded' }))).toBe('No runs below this one.');
    expect(emptyChildrenMessage(run({ status: 'running' }))).toBe('No runs below this one.');
  });
});

describe('summarise', () => {
  it('pluralises counts', () => {
    const one = { anomalies_created: 1, alerts_created: 1 };
    expect(summarise(run({ job_type: 'detect', ...one }))).toBe('1 new anomaly, 1 alert');
    expect(summarise(run({ job_type: 'pipeline', anomalies_created: 0, alerts_created: 2 }))).toBe(
      '0 new anomalies, 2 alerts',
    );
    expect(summarise(run({ job_type: 'ingest', rows_upserted: 1, rows_filled: 0 }))).toBe(
      '1 row changed, 0 filled',
    );
  });

  it('describes each job type by what it did', () => {
    expect(summarise(run({ job_type: 'ingest', rows_upserted: 5, rows_filled: 2 }))).toBe(
      '5 rows changed, 2 filled',
    );
    expect(summarise(run({ job_type: 'notify', notifications_sent: 3 }))).toBe('3 sent, 0 failed');
    expect(summarise(run({ job_type: 'backfill', details: { dry_run: true } }))).toContain(
      'dry run',
    );
  });
});
