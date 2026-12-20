import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { ApiClient, type AlertDetail } from '../../core/api/api-client';
import { ownErrorMessage } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';

export type UserStatus = 'acknowledged' | 'dismissed' | 'false_positive';

/** Mirrors the server's workflow table: which statuses a user may move an alert to. */
const ALLOWED: Record<string, readonly UserStatus[]> = {
  open: ['acknowledged', 'dismissed', 'false_positive'],
  acknowledged: ['dismissed', 'false_positive'],
};

const ACTIONS: Record<UserStatus, { testId: string; label: string; verb: string }> = {
  acknowledged: { testId: 'status-acknowledge', label: 'Acknowledge', verb: 'Acknowledge' },
  dismissed: { testId: 'status-dismiss', label: 'Dismiss', verb: 'Dismiss' },
  false_positive: {
    testId: 'status-false-positive',
    label: 'Mark as false positive',
    verb: 'Mark as false positive',
  },
};

export function allowedStatuses(status: string): readonly UserStatus[] {
  return ALLOWED[status] ?? [];
}

@Component({
  selector: 'app-alert-status-actions',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './alert-status-actions.html',
  styleUrl: './alert-status-actions.css',
})
export class AlertStatusActions {
  private readonly api = inject(ApiClient);
  private readonly toasts = inject(ToastService);

  readonly alertId = input.required<string>();
  readonly status = input.required<string>();
  /** The alert as the server returned it after the change. */
  readonly changed = output<AlertDetail>();

  protected readonly actions = computed(() =>
    allowedStatuses(this.status()).map((target) => ({ target, ...ACTIONS[target] })),
  );
  protected readonly pending = signal<UserStatus | null>(null);
  protected readonly saving = signal(false);
  protected readonly note = signal('');
  protected readonly dialogTitle = computed(() => {
    const target = this.pending();
    return target ? ACTIONS[target].verb : '';
  });
  private readonly noteField = viewChild<ElementRef<HTMLTextAreaElement>>('noteField');

  constructor() {
    // The dialog renders after `pending` changes; move focus to its note field once it exists.
    effect(() => this.noteField()?.nativeElement.focus());
  }

  protected open(target: UserStatus): void {
    this.note.set('');
    this.pending.set(target);
  }

  protected cancel(): void {
    if (!this.saving()) this.pending.set(null);
  }

  protected confirm(): void {
    const target = this.pending();
    if (!target || this.saving()) return;
    this.saving.set(true);
    const note = this.note().trim();
    this.api.changeAlertStatus(this.alertId(), { status: target, note: note || null }).subscribe({
      next: (alert) => {
        this.saving.set(false);
        this.pending.set(null);
        this.changed.emit(alert);
      },
      error: (error: unknown) => {
        this.saving.set(false);
        this.toasts.show(ownErrorMessage(error, 'Could not change the alert status. Try again.'));
      },
    });
  }
}
