import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { StaleBanner } from './stale-banner';

@Component({ template: '' })
class Blank {}

const STALE = {
  data_stale: true,
  reason: 'last_run_failed',
  message: 'Data may be out of date: last update failed at 06:32 on 17 Dec 2026.',
  last_success_at: '2026-12-16T01:04:10Z',
  latest_run: { id: 'r1', status: 'failed', error_code: 'AUTH_FAILED' },
};
const FRESH = { ...STALE, data_stale: false, reason: null, message: null };

describe('StaleBanner', () => {
  function setup() {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'a', component: Blank },
          { path: 'b', component: Blank },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(StaleBanner);
    fixture.detectChanges();
    const banner = () =>
      (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>(
        '[data-testid="stale-banner"]',
      );
    return { fixture, http, banner };
  }

  it('is hidden when the data is fresh', () => {
    const { fixture, http, banner } = setup();
    http.expectOne('/api/v1/status').flush(FRESH);
    fixture.detectChanges();
    expect(banner()).toBeNull();
  });

  it('shows the message with a link to the jobs page when the data is stale', () => {
    const { fixture, http, banner } = setup();
    http.expectOne('/api/v1/status').flush(STALE);
    fixture.detectChanges();
    expect(banner()?.getAttribute('role')).toBe('status');
    expect(banner()?.textContent).toContain('last update failed at 06:32 on 17 Dec 2026');
    expect(banner()?.querySelector('a')?.getAttribute('href')).toBe('/jobs');
  });

  it('asks again on every route change and hides once the data is fresh', async () => {
    const { fixture, http, banner } = setup();
    http.expectOne('/api/v1/status').flush(STALE);
    fixture.detectChanges();
    expect(banner()).not.toBeNull();

    await TestBed.inject(Router).navigateByUrl('/b');
    http.expectOne('/api/v1/status').flush(FRESH);
    fixture.detectChanges();
    expect(banner()).toBeNull();
  });

  it('keeps the last known state when the status request fails', async () => {
    const { fixture, http, banner } = setup();
    http.expectOne('/api/v1/status').flush(STALE);
    await TestBed.inject(Router).navigateByUrl('/a');
    http.expectOne('/api/v1/status').flush('boom', { status: 500, statusText: 'Server Error' });
    fixture.detectChanges();
    expect(banner()).not.toBeNull();
  });
});
