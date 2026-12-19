import { Injectable, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router, type ActivatedRouteSnapshot } from '@angular/router';
import { filter } from 'rxjs';
import { ApiClient, type Account } from './api/api-client';

/** Value of `?account=` that means "all accounts" (only honoured on routes with `allowAll`). */
export const ALL_ACCOUNTS = 'all';

function deepest(route: ActivatedRouteSnapshot): ActivatedRouteSnapshot {
  let current = route;
  while (current.firstChild) current = current.firstChild;
  return current;
}

@Injectable({ providedIn: 'root' })
export class AccountContext {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);

  private readonly loaded = signal(false);
  private readonly failedToLoad = signal(false);
  private readonly list = signal<readonly Account[]>([]);
  private readonly urlAccount = signal<string | null>(null);
  private requested = false;

  /** Accounts sorted by name. */
  readonly accounts = this.list.asReadonly();
  /** True when loading the accounts failed (the switcher then shows it is unavailable). */
  readonly unavailable = this.failedToLoad.asReadonly();
  /** Whether the current route offers an "All accounts" choice. */
  readonly allowAll = signal(false);

  /** Selected account id; '' means "all accounts". Null until accounts are loaded. */
  readonly selectedAccountId = computed<string | null>(() => {
    const accounts = this.list();
    if (!this.loaded() || accounts.length === 0) return null;
    const wanted = this.urlAccount();
    if (wanted === ALL_ACCOUNTS && this.allowAll()) return '';
    return accounts.find((account) => account.id === wanted)?.id ?? accounts[0].id;
  });

  readonly selectedAccount = computed<Account | null>(() => {
    const id = this.selectedAccountId();
    return this.list().find((account) => account.id === id) ?? null;
  });

  constructor() {
    this.readUrl();
    this.router.events
      .pipe(filter((event) => event instanceof NavigationEnd))
      .subscribe(() => this.readUrl());
  }

  /** Loads the accounts once; later calls do nothing. */
  load(): void {
    if (this.requested) return;
    this.requested = true;
    this.api.getAccounts().subscribe({
      next: (page) => {
        const sorted = [...page.items].sort((a, b) => a.name.localeCompare(b.name));
        this.list.set(sorted);
        this.failedToLoad.set(false);
        this.loaded.set(true);
      },
      error: () => {
        // The error interceptor already told the user; allow a retry on the next load().
        this.failedToLoad.set(true);
        this.requested = false;
      },
    });
  }

  /** Forgets the loaded accounts (on sign-in and sign-out, so one user never sees another's). */
  reset(): void {
    this.list.set([]);
    this.loaded.set(false);
    this.failedToLoad.set(false);
    this.requested = false;
  }

  /** Writes the selection to the URL (`?account=`), keeping the other query parameters. */
  select(id: string, options: { replaceUrl?: boolean } = {}): void {
    void this.router.navigate([], {
      queryParams: { account: id === '' ? ALL_ACCOUNTS : id },
      queryParamsHandling: 'merge',
      replaceUrl: options.replaceUrl ?? false,
    });
  }

  private readUrl(): void {
    const tree = this.router.parseUrl(this.router.url);
    const param = tree.queryParams['account'];
    this.urlAccount.set(typeof param === 'string' ? param : null);
    this.allowAll.set(deepest(this.router.routerState.snapshot.root).data['allowAll'] === true);
  }
}
