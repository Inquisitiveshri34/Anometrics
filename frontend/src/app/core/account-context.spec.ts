import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from './account-context';

@Component({ template: '' })
class Blank {}

const accounts = [
  { id: 'id-b', name: 'Zebra Shop' },
  { id: 'id-a', name: 'Alpha Store' },
];

describe('AccountContext', () => {
  let context: AccountContext;
  let router: Router;
  let http: HttpTestingController;

  async function setup(url: string): Promise<void> {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'overview', component: Blank },
          { path: 'alerts', component: Blank, data: { allowAll: true } },
        ]),
      ],
    });
    await RouterTestingHarness.create(url);
    context = TestBed.inject(AccountContext);
    router = TestBed.inject(Router);
    http = TestBed.inject(HttpTestingController);
    context.load();
    http
      .expectOne((r) => r.url === '/api/v1/accounts')
      .flush({ items: accounts, page: 1, page_size: 100, total: 2 });
  }

  afterEach(() => http.verify());

  it('reports the accounts as unavailable when loading fails, and can retry', async () => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    context = TestBed.inject(AccountContext);
    http = TestBed.inject(HttpTestingController);
    context.load();
    http
      .expectOne((r) => r.url === '/api/v1/accounts')
      .flush('', { status: 502, statusText: 'Bad Gateway' });
    expect(context.unavailable()).toBe(true);
    expect(context.accounts()).toEqual([]);
    expect(context.selectedAccountId()).toBeNull();

    context.load();
    http
      .expectOne((r) => r.url === '/api/v1/accounts')
      .flush({ items: accounts, page: 1, page_size: 100, total: 2 });
    expect(context.unavailable()).toBe(false);
    expect(context.accounts()).toHaveLength(2);
  });

  it('sorts accounts by name and selects the first by default', async () => {
    await setup('/overview');
    expect(context.accounts().map((a) => a.name)).toEqual(['Alpha Store', 'Zebra Shop']);
    expect(context.selectedAccountId()).toBe('id-a');
    expect(context.selectedAccount()?.name).toBe('Alpha Store');
  });

  it('reads the selection from the URL', async () => {
    await setup('/overview?account=id-b');
    expect(context.selectedAccountId()).toBe('id-b');
  });

  it('ignores an unknown account in the URL', async () => {
    await setup('/overview?account=nope');
    expect(context.selectedAccountId()).toBe('id-a');
  });

  it('replaces an account the user cannot see with the fallback in the URL', async () => {
    await setup('/overview?account=nope&range=30');
    await vi.waitFor(() => expect(router.url).toContain('account=id-a'));
    expect(router.url).not.toContain('nope');
    expect(router.url).toContain('range=30');
  });

  it('leaves a valid account and "all" in the URL alone', async () => {
    await setup('/alerts?account=all');
    expect(router.url).toContain('account=all');
  });

  it('writes the selection to the URL and keeps other parameters', async () => {
    await setup('/overview?range=30');
    context.select('id-b');
    await vi.waitFor(() => expect(router.url).toContain('account=id-b'));
    expect(router.url).toContain('range=30');
    expect(context.selectedAccountId()).toBe('id-b');
  });

  it('supports "all accounts" only on routes that allow it', async () => {
    await setup('/alerts');
    expect(context.allowAll()).toBe(true);
    context.select('');
    await vi.waitFor(() => expect(context.selectedAccountId()).toBe(''));
    await router.navigateByUrl('/overview?account=all');
    expect(context.allowAll()).toBe(false);
    expect(context.selectedAccountId()).toBe('id-a');
  });

  it('loads accounts only once', async () => {
    await setup('/overview');
    context.load();
    http.expectNone((r) => r.url === '/api/v1/accounts');
  });
});
