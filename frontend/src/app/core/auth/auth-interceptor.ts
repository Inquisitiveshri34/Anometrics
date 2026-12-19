import { HttpErrorResponse, type HttpInterceptorFn, type HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { type Observable, catchError, of, switchMap, throwError } from 'rxjs';
import { AuthSession } from './auth-session';

const API_PREFIX = '/api/v1/';
const AUTH_PREFIX = '/api/v1/auth/';

function problemCode(error: HttpErrorResponse): string | null {
  const body: unknown = error.error;
  return typeof body === 'object' && body !== null && 'code' in body
    ? String((body as { code: unknown }).code)
    : null;
}

/**
 * Adds the access token to API calls. When the API says the token expired, refreshes once and
 * retries the call once; if that fails too, the user is sent to the login page.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  if (!req.url.startsWith(API_PREFIX) || req.url.startsWith(AUTH_PREFIX)) return next(req);

  const session = inject(AuthSession);
  const router = inject(Router);
  const withToken = (token: string | null): HttpRequest<unknown> =>
    token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;

  const toLogin = (error: unknown): Observable<never> => {
    session.clear();
    if (!router.url.startsWith('/login')) {
      void router.navigate(['/login'], { queryParams: { next: router.url } });
    }
    return throwError(() => error);
  };

  const sentWith = session.accessToken();
  return next(withToken(sentWith)).pipe(
    catchError((error: unknown) => {
      if (!(error instanceof HttpErrorResponse) || error.status !== 401) {
        return throwError(() => error);
      }
      if (problemCode(error) !== 'TOKEN_EXPIRED') return toLogin(error);

      // Another request may already have refreshed while this one was in flight.
      const current = session.accessToken();
      const token$ = current !== null && current !== sentWith ? of(current) : session.refresh();
      return token$.pipe(
        catchError((refreshError: unknown) => toLogin(refreshError)),
        // The retry is outside any further retry: a second failure is final.
        switchMap((token) =>
          next(withToken(token)).pipe(
            catchError((retryError: unknown) =>
              retryError instanceof HttpErrorResponse && retryError.status === 401
                ? toLogin(retryError)
                : throwError(() => retryError),
            ),
          ),
        ),
      );
    }),
  );
};
