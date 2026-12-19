import { HttpErrorResponse, type HttpInterceptorFn } from '@angular/common/http';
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

/** Sign-in problems are shown on the login page, and a 401 elsewhere redirects to it. */
function isSilent(url: string, error: HttpErrorResponse): boolean {
  return error.status === 401 || url.startsWith('/api/v1/auth/');
}

export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const toasts = inject(ToastService);
  return next(req).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && !isSilent(req.url, error)) {
        toasts.show(messageFromError(error));
      }
      return throwError(() => error);
    }),
  );
};
