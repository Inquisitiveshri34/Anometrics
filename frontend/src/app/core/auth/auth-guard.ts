import { HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { type CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';
import { AuthSession } from './auth-session';

/**
 * Protects the app shell. The access token is only in memory, so on a first load or reload the
 * guard tries a silent refresh (using the cookie) before sending the user to the login page.
 *
 * Only a definite "not signed in" (401/403) redirects. If the server is unreachable or failing,
 * the shell still opens and shows its own "unavailable" state; calls then fail without a token
 * and the interceptor sends the user to the login page if the server really says so.
 */
export const authGuard: CanActivateFn = (_route, state) => {
  const session = inject(AuthSession);
  const router = inject(Router);
  if (session.isSignedIn()) return true;
  return session.refresh().pipe(
    map(() => true),
    catchError((error: unknown) =>
      of(
        error instanceof HttpErrorResponse && (error.status === 401 || error.status === 403)
          ? router.createUrlTree(['/login'], { queryParams: { next: state.url } })
          : true,
      ),
    ),
  );
};
