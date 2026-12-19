import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { NotificationsPanel, relativeTime } from './notifications-panel';

const ITEM = {
  id: 'n1',
  alert_id: '5d2b0000-0000-4000-8000-000000000001',
  severity: 'critical',
  campaign_name: 'Campaign X',
  headline: 'Spend is 3.2× the 14-day average',
  created_at: new Date(Date.now() - 5 * 60_000).toISOString(),
  read_at: null,
};

describe('relativeTime', () => {
  const now = Date.parse('2026-01-26T12:00:00Z');
  it.each([
    ['2026-01-26T11:59:30Z', 'just now'],
    ['2026-01-26T11:55:00Z', '5 min ago'],
    ['2026-01-26T09:00:00Z', '3 h ago'],
    ['2026-01-25T10:00:00Z', '1 day ago'],
    ['2026-01-23T12:00:00Z', '3 days ago'],
  ])('%s -> %s', (iso, expected) => {
    expect(relativeTime(iso, now)).toBe(expected);
  });
});

describe('NotificationsPanel', () => {
  function setup() {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(NotificationsPanel);
    fixture.detectChanges();
    http.expectOne('/api/v1/notifications/unread-count').flush({ count: 1 });
    const root = fixture.nativeElement as HTMLElement;
    const byId = (id: string) => root.querySelector<HTMLElement>(`[data-testid="${id}"]`);
    return { fixture, http, byId, root };
  }

  it('opens, loads the unread notifications and lists them', () => {
    const { fixture, http, byId, root } = setup();
    expect(byId('notifications-panel')).toBeNull();
    byId('notifications-button')?.click();
    const req = http.expectOne((r) => r.url === '/api/v1/notifications');
    expect(req.request.params.get('unread')).toBe('true');
    req.flush({ items: [ITEM], page: 1, page_size: 25, total: 1 });
    fixture.detectChanges();
    const items = root.querySelectorAll('[data-testid="notification-item"]');
    expect(items.length).toBe(1);
    expect(items[0].textContent).toContain('Campaign X');
    expect(items[0].textContent).toContain('Spend is 3.2×');
    expect(items[0].textContent).toContain('5 min ago');
  });

  it('marks the notification read and opens its alert', () => {
    const { fixture, http, byId, root } = setup();
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    byId('notifications-button')?.click();
    http
      .expectOne((r) => r.url === '/api/v1/notifications')
      .flush({ items: [ITEM], page: 1, page_size: 25, total: 1 });
    fixture.detectChanges();
    root.querySelector<HTMLElement>('[data-testid="notification-item"]')?.click();

    const read = http.expectOne('/api/v1/notifications/n1/read');
    expect(read.request.method).toBe('POST');
    read.flush(null, { status: 204, statusText: 'No Content' });
    http.expectOne('/api/v1/notifications/unread-count').flush({ count: 0 });
    fixture.detectChanges();

    expect(navigate).toHaveBeenCalledWith(['/alerts', ITEM.alert_id]);
    expect(byId('notifications-panel')).toBeNull();
  });

  it('says so when everything is read', () => {
    const { fixture, http, byId } = setup();
    byId('notifications-button')?.click();
    http
      .expectOne((r) => r.url === '/api/v1/notifications')
      .flush({ items: [], page: 1, page_size: 25, total: 0 });
    fixture.detectChanges();
    expect(byId('notifications-panel')?.textContent).toContain('all caught up');
  });
});
