import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { AccountContext } from '../account-context';

@Component({
  selector: 'app-account-switcher',
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './account-switcher.html',
  styleUrl: './account-switcher.css',
})
export class AccountSwitcher {
  protected readonly context = inject(AccountContext);

  protected choose(event: Event): void {
    this.context.select((event.target as HTMLSelectElement).value);
  }
}
