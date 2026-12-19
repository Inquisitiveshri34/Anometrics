import { ChangeDetectionStrategy, Component, computed, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { formatCount } from '../../shared/format';
import type { CampaignPage } from '../../core/api/api-client';

export type CampaignRow = CampaignPage['items'][number];
type Row = CampaignRow;
export type SortKey = 'name' | 'cost' | 'clicks' | 'conversions' | 'cpa' | 'open_alerts';

export const COLUMNS: readonly { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: 'name', label: 'Campaign' },
  { key: 'cost', label: 'Spend', numeric: true },
  { key: 'clicks', label: 'Clicks', numeric: true },
  { key: 'conversions', label: 'Conversions', numeric: true },
  { key: 'cpa', label: 'Cost per conversion', numeric: true },
  { key: 'open_alerts', label: 'Open alerts' },
];

function openTotal(row: Row): number {
  const a = row.open_alerts;
  return a.critical + a.warning + a.info;
}

function sortValue(row: Row, key: SortKey): string | number | null {
  switch (key) {
    case 'name':
      return row.name;
    case 'open_alerts':
      return openTotal(row);
    default:
      return row[key];
  }
}

/** Sorts rows; undefined values (null cost per conversion) always go last. */
export function sortRows(rows: readonly Row[], key: SortKey, ascending: boolean): Row[] {
  const factor = ascending ? 1 : -1;
  return [...rows].sort((a, b) => {
    const x = sortValue(a, key);
    const y = sortValue(b, key);
    if (x === null && y === null) return 0;
    if (x === null) return 1;
    if (y === null) return -1;
    const order = typeof x === 'string' ? x.localeCompare(y as string) : x - (y as number);
    return order * factor;
  });
}

@Component({
  selector: 'app-campaign-table',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './campaign-table.html',
  styleUrl: './campaign-table.css',
})
export class CampaignTable {
  readonly campaigns = input<readonly Row[]>([]);
  readonly loading = input<boolean>(false);

  protected readonly columns = COLUMNS;
  protected readonly sortKey = signal<SortKey | null>(null);
  protected readonly ascending = signal(true);

  /** Sorted rows with every displayed cell already formatted. */
  protected readonly rows = computed(() => {
    const key = this.sortKey();
    const rows = this.campaigns();
    const sorted = key ? sortRows(rows, key, this.ascending()) : [...rows];
    return sorted.map((row) => ({
      id: row.id,
      name: row.name,
      status: row.status,
      cost: row.cost_display,
      clicks: formatCount(row.clicks),
      conversions: formatCount(row.conversions),
      cpa: row.cpa_display,
      alerts: this.alertsText(row),
    }));
  });

  sortBy(key: SortKey): void {
    if (this.sortKey() === key) {
      this.ascending.update((value) => !value);
    } else {
      this.sortKey.set(key);
      this.ascending.set(true);
    }
  }

  protected ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
    if (this.sortKey() !== key) return 'none';
    return this.ascending() ? 'ascending' : 'descending';
  }

  private alertsText(row: Row): string {
    const { critical, warning, info } = row.open_alerts;
    const total = critical + warning + info;
    if (total === 0) return 'None';
    const parts = [
      critical ? `${critical} critical` : '',
      warning ? `${warning} warning` : '',
      info ? `${info} info` : '',
    ].filter(Boolean);
    return `${total} (${parts.join(', ')})`;
  }
}
