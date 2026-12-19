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

/**
 * The text for the one toast of a request whose caller shows its own error: the server's problem
 * `detail` for a client error (409, 422, ...), else the caller's own message. Server errors and
 * network failures keep the caller's message, since their detail is not for people.
 */
export function ownErrorMessage(error: unknown, fallback: string): string {
  if (!(error instanceof HttpErrorResponse) || error.status < 400 || error.status >= 500) {
    return fallback;
  }
  let body: unknown = error.error;
  if (typeof body === 'string') {
    try {
      body = JSON.parse(body);
    } catch {
      body = null;
    }
  }
  return nonEmpty((body as { detail?: unknown } | null)?.detail) ?? fallback;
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

/**
 * Set on a request whose caller shows its own message when it fails (a form's field errors or
 * "Could not mute the campaign"): the interceptor then raises no toast, so one error is one
 * message. Requests without it keep the generic toast.
 */
export const ERROR_IS_HANDLED = new HttpContextToken<boolean>(() => false);

/** Sign-in problems are shown on the login page, and a 401 elsewhere redirects to it. */
function isSilent(req: HttpRequest<unknown>, error: HttpErrorResponse): boolean {
  return (
    error.status === 401 ||
    req.url.startsWith('/api/v1/auth/') ||
    (error.status === 404 && req.context.get(NOT_FOUND_IS_HANDLED)) ||
    req.context.get(ERROR_IS_HANDLED)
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
