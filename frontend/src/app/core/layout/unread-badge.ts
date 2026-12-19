import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject } from '@angular/core';
import { Notifications, POLL_MS } from '../notifications';

@Component({
  selector: 'app-unread-badge',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './unread-badge.html',
  styleUrl: './unread-badge.css',
})
export class UnreadBadge {
  private readonly notifications = inject(Notifications);
  protected readonly count = this.notifications.unread;
  protected readonly label = computed(() => `${this.count()} unread alerts`);

  constructor() {
    this.notifications.refreshCount();
    const timer = setInterval(() => this.notifications.refreshCount(), POLL_MS);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }
}
