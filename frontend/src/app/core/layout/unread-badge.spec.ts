import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Notifications, POLL_MS } from '../notifications';
import { UnreadBadge } from './unread-badge';

describe('UnreadBadge', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
  });
  afterEach(() => vi.useRealTimers());

  function setup() {
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(UnreadBadge);
    fixture.detectChanges();
    const badge = () =>
      (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>(
        '[data-testid="unread-badge"]',
      );
    const answer = (count: number) => {
      http.expectOne('/api/v1/notifications/unread-count').flush({ count });
      fixture.detectChanges();
    };
    return { fixture, http, badge, answer };
  }

  it('shows the number with an accessible label', () => {
    const { badge, answer } = setup();
    answer(3);
    expect(badge()?.textContent?.trim()).toBe('3');
    expect(badge()?.getAttribute('aria-label')).toBe('3 unread alerts');
  });

  it('is hidden when nothing is unread', () => {
    const { badge, answer } = setup();
    answer(0);
    expect(badge()).toBeNull();
  });

  it('asks again every 60 seconds', () => {
    const { fixture, answer, badge } = setup();
    answer(1);
    vi.advanceTimersByTime(POLL_MS);
    answer(2);
    expect(badge()?.textContent?.trim()).toBe('2');
    fixture.destroy();
    vi.advanceTimersByTime(POLL_MS * 2);
    TestBed.inject(HttpTestingController).verify();
  });

  it('updates after a notification is read', () => {
    const { http, badge, answer, fixture } = setup();
    answer(2);
    TestBed.inject(Notifications).markRead('n1').subscribe();
    http.expectOne('/api/v1/notifications/n1/read').flush(null, { status: 204, statusText: 'x' });
    answer(1);
    fixture.detectChanges();
    expect(badge()?.textContent?.trim()).toBe('1');
  });
});
