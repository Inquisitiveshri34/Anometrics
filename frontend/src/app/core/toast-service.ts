import { Injectable, signal } from '@angular/core';

export interface Toast {
  id: number;
  message: string;
}

export const TOAST_LIFETIME_MS = 6000;

@Injectable({ providedIn: 'root' })
export class ToastService {
  private nextId = 1;
  private readonly queue = signal<readonly Toast[]>([]);
  readonly toasts = this.queue.asReadonly();

  show(message: string): void {
    const id = this.nextId++;
    this.queue.update((toasts) => [...toasts, { id, message }]);
    setTimeout(() => this.dismiss(id), TOAST_LIFETIME_MS);
  }

  dismiss(id: number): void {
    this.queue.update((toasts) => toasts.filter((toast) => toast.id !== id));
  }
}
