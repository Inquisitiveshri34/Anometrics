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

export const errorInterceptor: HttpInterceptorFn = (req, next) => {
  const toasts = inject(ToastService);
  return next(req).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse) {
        toasts.show(messageFromError(error));
      }
      return throwError(() => error);
    }),
  );
};
