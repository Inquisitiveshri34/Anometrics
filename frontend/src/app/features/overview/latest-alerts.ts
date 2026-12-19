import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { RouterLink } from '@angular/router';
import type { AlertPage } from '../../core/api/api-client';
import { SeverityBadge } from '../../shared/components/severity-badge/severity-badge';

@Component({
  selector: 'app-latest-alerts',
  imports: [RouterLink, SeverityBadge],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './latest-alerts.html',
})
export class LatestAlerts {
  readonly alerts = input<AlertPage['items']>([]);
  readonly loading = input<boolean>(false);
}
