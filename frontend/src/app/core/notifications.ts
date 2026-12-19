import { Injectable, inject, signal } from '@angular/core';
import { catchError, of, type Observable, tap } from 'rxjs';
import { ApiClient, type NotificationItem } from './api/api-client';

/** How often the unread count is refreshed while a page is open. */
export const POLL_MS = 60_000;

/** The signed-in user's in-app notifications; shared by the badge and the panel. */
@Injectable({ providedIn: 'root' })
export class Notifications {
  private readonly api = inject(ApiClient);
  private readonly unreadSignal = signal(0);
  private readonly itemsSignal = signal<readonly NotificationItem[]>([]);
  private readonly failedSignal = signal(false);

  readonly unread = this.unreadSignal.asReadonly();
  readonly items = this.itemsSignal.asReadonly();
  readonly failed = this.failedSignal.asReadonly();

  refreshCount(): void {
    this.api
      .getUnreadCount()
      .pipe(catchError(() => of(null)))
      .subscribe((result) => {
        if (result) this.unreadSignal.set(result.count);
      });
  }

  /** The newest unread notifications, for the panel. */
  loadItems(): void {
    this.api.getNotifications({ unread: true }).subscribe({
      next: (page) => {
        this.failedSignal.set(false);
        this.itemsSignal.set(page.items);
      },
      error: () => this.failedSignal.set(true),
    });
  }

  /** Mark one notification read; the count and the list follow without waiting for the poll. */
  markRead(id: string): Observable<void> {
    return this.api.markNotificationRead(id).pipe(
      tap(() => {
        if (this.itemsSignal().some((item) => item.id === id)) {
          this.itemsSignal.update((items) => items.filter((item) => item.id !== id));
        }
        this.refreshCount();
      }),
    );
  }

  reset(): void {
    this.unreadSignal.set(0);
    this.itemsSignal.set([]);
  }
}
