import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

const LABELS: Record<string, { icon: string; text: string }> = {
  critical: { icon: '▲', text: 'Critical' },
  warning: { icon: '●', text: 'Warning' },
  info: { icon: '◆', text: 'Info' },
};

@Component({
  selector: 'app-severity-badge',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './severity-badge.html',
  styleUrl: './severity-badge.css',
})
export class SeverityBadge {
  readonly severity = input.required<string>();
  protected readonly view = computed(
    () => LABELS[this.severity()] ?? { icon: '', text: this.severity() },
  );
}
