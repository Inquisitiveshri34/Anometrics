import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { App } from './app';
import { routes } from './app.routes';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  it('renders the product name from the shell and redirects to the overview', async () => {
    const harness = await RouterTestingHarness.create('/');
    TestBed.inject(HttpTestingController)
      .expectOne((r) => r.url === '/api/v1/accounts')
      .flush({ items: [], page: 1, page_size: 100, total: 0 });
    harness.detectChanges();
    const title = (harness.fixture.nativeElement as HTMLElement).querySelector(
      '[data-testid="app-title"]',
    );
    expect(title?.textContent).toContain('Anometrics');
    expect(TestBed.inject(Router).url).toBe('/overview');
  });
});
