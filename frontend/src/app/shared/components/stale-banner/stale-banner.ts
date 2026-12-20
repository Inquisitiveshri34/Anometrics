import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink } from '@angular/router';
import { catchError, filter, of, startWith, switchMap } from 'rxjs';
import { ApiClient, type DataStatus } from '../../../core/api/api-client';

/** Tells every page when the data may be out of date; checked again on each route change. */
@Component({
  selector: 'app-stale-banner',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './stale-banner.html',
  styleUrl: './stale-banner.css',
})
export class StaleBanner {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);

  protected readonly status = signal<DataStatus | null>(null);

  constructor() {
    this.router.events
      .pipe(
        filter((event) => event instanceof NavigationEnd),
        startWith(null),
        // A failed status call must not hide the page or the last known state.
        switchMap(() => this.api.getStatus().pipe(catchError(() => of(null)))),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((status) => {
        if (status) this.status.set(status);
      });
  }
}
