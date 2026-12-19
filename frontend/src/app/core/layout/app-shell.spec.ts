import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';

describe('AppShell', () => {
  let root: HTMLElement;
  let http: HttpTestingController;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    });
    const harness = await RouterTestingHarness.create('/overview');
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
});
