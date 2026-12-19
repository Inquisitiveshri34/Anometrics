import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  linkedSignal,
  output,
  signal,
} from '@angular/core';
import { ApiClient, type MuteDays } from '../../core/api/api-client';
import { ToastService } from '../../core/toast-service';

export const MUTE_DAYS: readonly MuteDays[] = [1, 3, 7, 14];

const DATE = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
});

interface ActiveMute {
  id: string;
  until: string;
}

@Component({
  selector: 'app-mute-dialog',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './mute-dialog.html',
  styleUrl: './mute-dialog.css',
})
export class MuteDialog {
  private readonly api = inject(ApiClient);
  private readonly toasts = inject(ToastService);

  readonly campaignId = input.required<string>();
  /** The campaign's active mute, if any (null when it is not muted). */
  readonly mutedUntil = input<string | null>(null);
  readonly muteId = input<string | null>(null);
  /** Emitted after a mute starts or ends, so the page can refresh what it shows. */
  readonly changed = output<void>();

  protected readonly days = MUTE_DAYS;
  protected readonly open = signal(false);
  protected readonly saving = signal(false);
  protected readonly selectedDays = signal<MuteDays>(1);
  protected readonly reason = signal('');

  /** Follows the inputs, and is replaced locally as soon as the user mutes or ends a mute. */
  private readonly active = linkedSignal<ActiveMute | null>(() => {
    const until = this.mutedUntil();
    const id = this.muteId();
    return until && id ? { id, until } : null;
  });
  protected readonly label = computed(() => {
    const mute = this.active();
    return mute ? `Muted until ${DATE.format(new Date(mute.until))}` : null;
  });

  protected openDialog(): void {
    this.reason.set('');
    this.selectedDays.set(1);
    this.open.set(true);
  }

  protected cancel(): void {
    if (!this.saving()) this.open.set(false);
  }

  protected choose(event: Event): void {
    this.selectedDays.set(Number((event.target as HTMLSelectElement).value) as MuteDays);
  }

  protected confirm(): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.api.muteCampaign(this.campaignId(), this.selectedDays(), this.reason().trim()).subscribe({
      next: (mute) => {
        this.saving.set(false);
        this.open.set(false);
        this.active.set({ id: mute.id, until: mute.ends_at });
        this.changed.emit();
      },
      error: () => {
        this.saving.set(false);
        this.toasts.show('Could not mute the campaign. Try again.');
      },
    });
  }

  protected end(): void {
    const mute = this.active();
    if (!mute || this.saving()) return;
    this.saving.set(true);
    this.api.endMute(this.campaignId(), mute.id).subscribe({
      next: () => {
        this.saving.set(false);
        this.active.set(null);
        this.changed.emit();
      },
      error: () => {
        this.saving.set(false);
        this.toasts.show('Could not end the mute. Try again.');
      },
    });
  }
}
