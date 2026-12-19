import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import type { Kpis } from '../../../core/api/api-client';

type Kpi = Kpis['kpis'][number];

@Component({
  selector: 'app-kpi-card',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './kpi-card.html',
  styleUrl: './kpi-card.css',
})
export class KpiCard {
  readonly kpi = input<Kpi | null>(null);
  readonly label = input.required<string>();
  readonly periodDays = input<number>(7);
  readonly loading = input<boolean>(false);

  protected readonly value = computed(() => {
    const kpi = this.kpi();
    return kpi && kpi.value !== null ? kpi.value_display : '—';
  });

  /** Words always say better/worse; colour is only a second cue. */
  protected readonly change = computed(() => {
    const kpi = this.kpi();
    if (!kpi || kpi.change_pct === null) return { text: 'No previous data', tone: 'none' };
    const days = this.periodDays();
    const verdict = kpi.is_good ? 'better' : 'worse';
    const tone = kpi.is_good ? 'good' : 'bad';
    if (kpi.direction === 'flat') {
      return { text: `No change vs previous ${days} days (${verdict})`, tone };
    }
    const pct = (Math.abs(kpi.change_pct) * 100).toFixed(1);
    const word = kpi.direction === 'up' ? 'Up' : 'Down';
    return { text: `${word} ${pct}% vs previous ${days} days (${verdict})`, tone };
  });
}
