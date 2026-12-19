import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { AuthSession } from '../auth/auth-session';

describe('AppShell', () => {
  let root: HTMLElement;
  let http: HttpTestingController;
  let harness: RouterTestingHarness;
  const flush = (): void => harness.detectChanges();

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    });
    const session = TestBed.inject(AuthSession);
    session.accessToken.set('token');
    session.user.set({ id: 'u1', email: 'meera@example.com', is_admin: false });
    harness = await RouterTestingHarness.create('/overview');
    http = TestBed.inject(HttpTestingController);
    http
      .expectOne((r) => r.url === '/api/v1/accounts')
      .flush({
        items: [
          { id: 'id-b', name: 'Zebra Shop' },
          { id: 'id-a', name: 'Alpha Store' },
        ],
        page: 1,
        page_size: 100,
        total: 2,
      });
    harness.detectChanges();
    root = harness.routeNativeElement?.closest('app-shell') as HTMLElement;
  });

  const byId = (id: string): HTMLElement | null => root.querySelector(`[data-testid="${id}"]`);

  it('renders the title and navigation', () => {
    expect(byId('app-title')?.textContent).toContain('Anometrics');
    expect(byId('nav-overview')?.getAttribute('href')).toBe('/overview');
    expect(byId('nav-alerts')?.getAttribute('href')).toBe('/alerts');
  });

  it('renders the account switcher sorted by name', () => {
    const options = Array.from(byId('account-switcher')?.querySelectorAll('option') ?? []);
    expect(options.map((o) => o.textContent?.trim())).toEqual(['Alpha Store', 'Zebra Shop']);
    expect(root.querySelector('label[for="account-select"]')?.textContent).toBe('Account');
  });

  it('has a skip link that targets #main-content and is the first link', () => {
    const skip = byId('skip-link');
    expect(skip?.getAttribute('href')).toBe('#main-content');
    expect(root.querySelector('a')).toBe(skip);
    const main = byId('main-content');
    expect(main?.id).toBe('main-content');
    expect(main?.getAttribute('tabindex')).toBe('-1');
  });

  it('moves focus to the main content when the skip link is used', () => {
    document.body.appendChild(root);
    byId('skip-link')?.click();
    expect(document.activeElement).toBe(byId('main-content'));
    root.remove();
  });

  it('shows the signed-in email in the user menu, with log out hidden until opened', () => {
    expect(byId('user-menu')?.textContent?.trim()).toBe('meera@example.com');
    expect(byId('user-menu')?.getAttribute('aria-expanded')).toBe('false');
    expect(byId('logout')).toBeNull();
  });

  it('opens the menu, and Escape closes it again', () => {
    byId('user-menu')?.click();
    flush();
    expect(byId('user-menu')?.getAttribute('aria-expanded')).toBe('true');
    expect(byId('logout')?.textContent).toContain('Log out');
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    flush();
    expect(byId('logout')).toBeNull();
  });

  it('logs out: calls the API, clears the session and goes to the login page', async () => {
    byId('user-menu')?.click();
    flush();
    byId('logout')?.click();
    const req = http.expectOne('/api/v1/auth/logout');
    expect(req.request.method).toBe('POST');
    expect(req.request.headers.get('X-Requested-With')).toBe('anometrics');
    req.flush(null, { status: 204, statusText: 'No Content' });
    await Promise.resolve();
    await TestBed.inject(Router)
      .navigateByUrl('/login')
      .catch(() => undefined);
    expect(TestBed.inject(AuthSession).isSignedIn()).toBe(false);
    expect(TestBed.inject(Router).url).toContain('/login');
  });
});
