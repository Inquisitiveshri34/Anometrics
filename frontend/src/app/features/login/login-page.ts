import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { AccountContext } from '../../core/account-context';
import { AuthSession } from '../../core/auth/auth-session';

const DEFAULT_TARGET = '/overview';

/** Only same-site paths are allowed as a post-login target (no `//host`, no other pages). */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) {
    return DEFAULT_TARGET;
  }
  return next.startsWith('/login') ? DEFAULT_TARGET : next;
}

function problemText(error: unknown): string {
  if (error instanceof HttpErrorResponse && typeof error.error === 'object' && error.error) {
    const { title, detail } = error.error as { title?: unknown; detail?: unknown };
    const parts = [title, detail].filter((p): p is string => typeof p === 'string' && p !== '');
    if (parts.length > 0) return parts.join('. ');
  }
  return 'We could not sign you in. Check your connection and try again.';
}

@Component({
  selector: 'app-login-page',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './login-page.html',
  styleUrl: './login-page.css',
})
export class LoginPage {
  private readonly session = inject(AuthSession);
  private readonly accounts = inject(AccountContext);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly email = signal('');
  protected readonly password = signal('');
  protected readonly error = signal<string | null>(null);
  protected readonly submitting = signal(false);

  protected setEmail(event: Event): void {
    this.email.set((event.target as HTMLInputElement).value);
  }

  protected setPassword(event: Event): void {
    this.password.set((event.target as HTMLInputElement).value);
  }

  protected submit(event: Event): void {
    event.preventDefault();
    if (this.submitting()) return;
    if (this.email().trim() === '' || this.password() === '') {
      this.error.set('Enter your email and password.');
      return;
    }
    this.error.set(null);
    this.submitting.set(true);
    this.session.login(this.email().trim(), this.password()).subscribe({
      next: () => {
        this.accounts.reset(); // never show the previous user's accounts
        void this.router.navigateByUrl(safeNext(this.route.snapshot.queryParamMap.get('next')));
      },
      error: (error: unknown) => {
        this.error.set(problemText(error));
        this.submitting.set(false);
      },
    });
  }
}
