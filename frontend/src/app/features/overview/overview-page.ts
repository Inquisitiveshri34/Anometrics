import { ChangeDetectionStrategy, Component } from '@angular/core';
import { EmptyState } from '../../shared/components/empty-state/empty-state';

/** Placeholder; the real overview is built in PR-14. */
@Component({
  selector: 'app-overview-page',
  imports: [EmptyState],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './overview-page.html',
})
export class OverviewPage {}
