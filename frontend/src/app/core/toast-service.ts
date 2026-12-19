import { Injectable, signal } from '@angular/core';

export type ToastKind = 'error' | 'success';

export interface Toast {
  id: number;
  message: string;
  kind: ToastKind;
}

/** Long enough to read an error; toasts can also be dismissed by hand. */
export const TOAST_LIFETIME_MS = 10_000;

@Injectable({ providedIn: 'root' })
export class ToastService {
  private nextId = 1;
  private readonly queue = signal<readonly Toast[]>([]);
  readonly toasts = this.queue.asReadonly();

  /** An error (red, announced at once). */
  show(message: string): void {
    this.add(message, 'error');
  }

  /** A confirmation that something worked (green, announced politely). */
  success(message: string): void {
    this.add(message, 'success');
  }

  private add(message: string, kind: ToastKind): void {
    // Several calls failing at once would otherwise stack identical messages.
    if (this.queue().some((toast) => toast.message === message && toast.kind === kind)) return;
    const id = this.nextId++;
    this.queue.update((toasts) => [...toasts, { id, message, kind }]);
    setTimeout(() => this.dismiss(id), TOAST_LIFETIME_MS);
  }

  dismiss(id: number): void {
    this.queue.update((toasts) => toasts.filter((toast) => toast.id !== id));
  }
}
