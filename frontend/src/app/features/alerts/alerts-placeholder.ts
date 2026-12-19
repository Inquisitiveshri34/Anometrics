import { ChangeDetectionStrategy, Component } from '@angular/core';
import { EmptyState } from '../../shared/components/empty-state/empty-state';

/** Placeholder; replaced by the alert list in PR-16. */
@Component({
  selector: 'app-alerts-placeholder',
  imports: [EmptyState],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h1>Alerts</h1>
    <app-empty-state title="Coming soon" message="The alert list will appear here." />
  `,
})
export class AlertsPlaceholder {}
