import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  HostListener,
  inject,
  signal,
} from '@angular/core';
import { Router } from '@angular/router';
import { SeverityBadge } from '../../shared/components/severity-badge/severity-badge';
import { type NotificationItem } from '../api/api-client';
import { Notifications } from '../notifications';
import { UnreadBadge } from './unread-badge';

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

/** "just now", "5 min ago", "3 h ago", "2 days ago". */
export function relativeTime(iso: string, now: number = Date.now()): string {
  const elapsed = Math.max(0, now - Date.parse(iso));
  if (elapsed < MINUTE_MS) return 'just now';
  if (elapsed < HOUR_MS) return `${Math.floor(elapsed / MINUTE_MS)} min ago`;
  if (elapsed < DAY_MS) return `${Math.floor(elapsed / HOUR_MS)} h ago`;
  const days = Math.floor(elapsed / DAY_MS);
  return `${days} ${days === 1 ? 'day' : 'days'} ago`;
}

@Component({
  selector: 'app-notifications-panel',
  imports: [SeverityBadge, UnreadBadge],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './notifications-panel.html',
  styleUrl: './notifications-panel.css',
})
export class NotificationsPanel {
  private readonly notifications = inject(Notifications);
  private readonly router = inject(Router);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  protected readonly open = signal(false);
  protected readonly items = this.notifications.items;
  protected readonly failed = this.notifications.failed;
  protected readonly relativeTime = relativeTime;

  protected toggle(): void {
    const next = !this.open();
    this.open.set(next);
    if (next) this.notifications.loadItems();
  }

  protected choose(item: NotificationItem): void {
    this.open.set(false);
    this.notifications.markRead(item.id).subscribe({ error: () => undefined });
    void this.router.navigate(['/alerts', item.alert_id]);
  }

  @HostListener('document:keydown.escape')
  protected closeOnEscape(): void {
    if (!this.open()) return;
    this.open.set(false);
    this.host.nativeElement
      .querySelector<HTMLElement>('[data-testid="notifications-button"]')
      ?.focus();
  }

  @HostListener('document:click', ['$event'])
  protected closeOnOutsideClick(event: Event): void {
    if (this.open() && !this.host.nativeElement.contains(event.target as Node)) {
      this.open.set(false);
    }
  }
}
