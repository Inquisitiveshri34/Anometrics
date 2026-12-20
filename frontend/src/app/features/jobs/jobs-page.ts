import { ChangeDetectionStrategy, Component, inject, signal, type OnInit } from '@angular/core';
import { ApiClient, type JobRun } from '../../core/api/api-client';
import { EmptyState } from '../../shared/components/empty-state/empty-state';

/** How many of the latest runs the page lists. */
export const RUN_LIMIT = 30;

interface Children {
  status: 'loading' | 'ready' | 'error';
  runs: readonly JobRun[];
}

const WHEN = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

export function formatWhen(timestamp: string | null): string {
  return timestamp ? WHEN.format(new Date(timestamp)) : '—';
}

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

function outcome(run: JobRun): string {
  return `${plural(run.anomalies_created, 'new anomaly', 'new anomalies')}, ${plural(run.alerts_created, 'alert', 'alerts')}`;
}

/** One short line of what a run did, by job type. */
export function summarise(run: JobRun): string {
  switch (run.job_type) {
    case 'ingest':
      return `${plural(run.rows_upserted, 'row', 'rows')} changed, ${run.rows_filled} filled`;
    case 'notify':
      return `${run.notifications_sent} sent, ${run.notifications_failed} failed`;
    case 'backfill':
      return outcome(run) + (run.details?.['dry_run'] ? ' (dry run)' : '');
    default:
      return outcome(run);
  }
}

/** What to say when an expanded run has nothing below it. */
export function emptyChildrenMessage(run: JobRun): string {
  return run.status === 'failed'
    ? 'This run failed before it reached any account.'
    : 'No runs below this one.';
}

@Component({
  selector: 'app-jobs-page',
  imports: [EmptyState],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './jobs-page.html',
  styleUrl: './jobs-page.css',
})
export class JobsPage implements OnInit {
  private readonly api = inject(ApiClient);

  protected readonly runs = signal<readonly JobRun[]>([]);
  protected readonly loading = signal(true);
  protected readonly failed = signal(false);
  protected readonly children = signal<Readonly<Record<string, Children>>>({});

  protected readonly runLimit = RUN_LIMIT;
  protected readonly formatWhen = formatWhen;
  protected readonly summarise = summarise;
  protected readonly emptyChildrenMessage = emptyChildrenMessage;

  ngOnInit(): void {
    this.api.getJobRuns({ page_size: RUN_LIMIT }).subscribe({
      next: (page) => {
        this.runs.set(page.items);
        this.loading.set(false);
      },
      error: () => {
        this.failed.set(true);
        this.loading.set(false);
      },
    });
  }

  protected isOpen(id: string): boolean {
    return id in this.children();
  }

  /** Show or hide the runs below this one; they are fetched the first time. */
  protected toggle(id: string): void {
    if (this.isOpen(id)) {
      this.children.update((all) => {
        const rest = { ...all };
        delete rest[id];
        return rest;
      });
      return;
    }
    this.children.update((all) => ({ ...all, [id]: { status: 'loading', runs: [] } }));
    this.api.getJobRun(id).subscribe({
      next: (detail) =>
        this.children.update((all) =>
          id in all ? { ...all, [id]: { status: 'ready', runs: detail.children } } : all,
        ),
      error: () =>
        this.children.update((all) =>
          id in all ? { ...all, [id]: { status: 'error', runs: [] } } : all,
        ),
    });
  }
}
