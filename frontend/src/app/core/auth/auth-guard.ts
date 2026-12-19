import { inject } from '@angular/core';
import { type CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';
import { AuthSession } from './auth-session';

/**
 * Protects the app shell. The access token is only in memory, so on a first load or reload the
 * guard tries a silent refresh (using the cookie) before sending the user to the login page.
 */
export const authGuard: CanActivateFn = (_route, state) => {
  const session = inject(AuthSession);
  const router = inject(Router);
  if (session.isSignedIn()) return true;
  return session.refresh().pipe(
    map(() => true),
    catchError(() => of(router.createUrlTree(['/login'], { queryParams: { next: state.url } }))),
  );
};
