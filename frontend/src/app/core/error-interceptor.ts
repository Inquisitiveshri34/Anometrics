import {
  HttpContextToken,
  HttpErrorResponse,
  type HttpInterceptorFn,
  type HttpRequest,
} from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { ToastService } from './toast-service';

const FALLBACK_MESSAGE = 'Something went wrong.';

function nonEmpty(value: unknown): string | null {
  return typeof value === 'string' && value.trim() !== '' ? value : null;
}

/** Picks the most readable text from a problem-details body: detail, then title. */
export function messageFromError(error: HttpErrorResponse): string {
  let body: unknown = error.error;
  if (typeof body === 'string') {
    try {
      body = JSON.parse(body);
    } catch {
      body = null;
    }
  }
  const problem = (body ?? {}) as { detail?: unknown; title?: unknown };
  return nonEmpty(problem.detail) ?? nonEmpty(problem.title) ?? FALLBACK_MESSAGE;
}

/**
 * Set on a detail request whose page shows its own "not found" state: a 404 then raises no toast
 * (any other error still does).
 */
export const NOT_FOUND_IS_HANDLED = new HttpContextToken<boolean>(() => false);

/** Set on a form submit whose 422 answer is shown next to the fields: no toast for that one. */
export const FIELD_ERRORS_ARE_HANDLED = new HttpContextToken<boolean>(() => false);

/** Sign-in problems are shown on the login page, and a 401 elsewhere redirects to it. */
function isSilent(req: HttpRequest<unknown>, error: HttpErrorResponse): boolean {
  return (
    error.status === 401 ||
    req.url.startsWith('/api/v1/auth/') ||
    (error.status === 404 && req.context.get(NOT_FOUND_IS_HANDLED)) ||
    (error.status === 422 && req.context.get(FIELD_ERRORS_ARE_HANDLED))
  );
}

export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const toasts = inject(ToastService);
  return next(req).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && !isSilent(req, error)) {
        toasts.show(messageFromError(error));
      }
      return throwError(() => error);
    }),
  );
};
