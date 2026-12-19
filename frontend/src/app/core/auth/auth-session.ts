import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { type Observable, catchError, finalize, map, of, shareReplay, tap } from 'rxjs';
import type { components } from '../api/schema';

type LoginResponse = components['schemas']['LoginResponse'];
export type SessionUser = LoginResponse['user'];

const AUTH_URL = '/api/v1/auth';
/** Refresh and logout need this header (the API rejects cross-site form posts without it). */
const CSRF_HEADERS = { 'X-Requested-With': 'anometrics' };

/**
 * The signed-in user and their short-lived access token. The token lives in memory only, so a
 * reload starts signed out until `refresh()` succeeds with the HttpOnly refresh cookie.
 */
@Injectable({ providedIn: 'root' })
export class AuthSession {
  private readonly http = inject(HttpClient);
  private inflightRefresh: Observable<string> | null = null;

  readonly accessToken = signal<string | null>(null);
  readonly user = signal<SessionUser | null>(null);
  readonly isSignedIn = computed(() => this.accessToken() !== null);

  login(email: string, password: string): Observable<SessionUser> {
    return this.http
      .post<LoginResponse>(`${AUTH_URL}/login`, { email, password })
      .pipe(map((response) => this.accept(response)));
  }

  /**
   * Trades the refresh cookie for a new access token. Calls that overlap share one request:
   * the API rotates the cookie on every use, so a second parallel call would look like reuse.
   */
  refresh(): Observable<string> {
    this.inflightRefresh ??= this.http
      .post<LoginResponse>(`${AUTH_URL}/refresh`, null, { headers: CSRF_HEADERS })
      .pipe(
        map((response) => {
          this.accept(response);
          return response.access_token;
        }),
        finalize(() => (this.inflightRefresh = null)),
        shareReplay({ bufferSize: 1, refCount: false }),
      );
    return this.inflightRefresh;
  }

  /** Revokes the refresh token on the server, then forgets everything in memory. */
  logout(): Observable<void> {
    return this.http.post<void>(`${AUTH_URL}/logout`, null, { headers: CSRF_HEADERS }).pipe(
      catchError(() => of(undefined)), // signing out locally must work even if the call fails
      tap(() => this.clear()),
      map(() => undefined),
    );
  }

  clear(): void {
    this.accessToken.set(null);
    this.user.set(null);
  }

  private accept(response: LoginResponse): SessionUser {
    this.accessToken.set(response.access_token);
    this.user.set(response.user);
    return response.user;
  }
}
