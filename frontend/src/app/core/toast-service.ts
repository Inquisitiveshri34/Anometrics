import { Injectable, signal } from '@angular/core';

export interface Toast {
  id: number;
  message: string;
}

/** Long enough to read an error; toasts can also be dismissed by hand. */
export const TOAST_LIFETIME_MS = 10_000;

@Injectable({ providedIn: 'root' })
export class ToastService {
  private nextId = 1;
  private readonly queue = signal<readonly Toast[]>([]);
  readonly toasts = this.queue.asReadonly();

  show(message: string): void {
    // Several calls failing at once would otherwise stack identical messages.
    if (this.queue().some((toast) => toast.message === message)) return;
    const id = this.nextId++;
    this.queue.update((toasts) => [...toasts, { id, message }]);
    setTimeout(() => this.dismiss(id), TOAST_LIFETIME_MS);
  }

  dismiss(id: number): void {
    this.queue.update((toasts) => toasts.filter((toast) => toast.id !== id));
  }
}
