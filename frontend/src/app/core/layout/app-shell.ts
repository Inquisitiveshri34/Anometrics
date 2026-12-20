import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  HostListener,
  inject,
  signal,
  type OnInit,
} from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { StaleBanner } from '../../shared/components/stale-banner/stale-banner';
import { ToastHost } from '../../shared/components/toast-host/toast-host';
import { AccountContext } from '../account-context';
import { AuthSession } from '../auth/auth-session';
import { Notifications } from '../notifications';
import { AccountSwitcher } from './account-switcher';
import { NotificationsPanel } from './notifications-panel';

@Component({
  selector: 'app-shell',
  imports: [
    RouterLink,
    RouterLinkActive,
    RouterOutlet,
    AccountSwitcher,
    NotificationsPanel,
    StaleBanner,
    ToastHost,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './app-shell.html',
  styleUrl: './app-shell.css',
})
export class AppShell implements OnInit {
  private readonly accounts = inject(AccountContext);
  private readonly session = inject(AuthSession);
  private readonly notifications = inject(Notifications);
  private readonly router = inject(Router);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  protected readonly user = this.session.user;
  protected readonly menuOpen = signal(false);

  ngOnInit(): void {
    this.accounts.load();
  }

  protected skipToMain(event: Event, main: HTMLElement): void {
    event.preventDefault();
    main.focus();
  }

  protected toggleMenu(): void {
    this.menuOpen.update((open) => !open);
  }

  protected logout(): void {
    this.menuOpen.set(false);
    this.session.logout().subscribe(() => {
      this.accounts.reset();
      this.notifications.reset();
      void this.router.navigate(['/login']);
    });
  }

  @HostListener('document:keydown.escape')
  protected closeMenuOnEscape(): void {
    if (!this.menuOpen()) return;
    this.menuOpen.set(false);
    this.host.nativeElement.querySelector<HTMLElement>('[data-testid="user-menu"]')?.focus();
  }

  @HostListener('document:click', ['$event'])
  protected closeMenuOnOutsideClick(event: Event): void {
    const menu = this.host.nativeElement.querySelector('.user');
    if (this.menuOpen() && menu && !menu.contains(event.target as Node)) this.menuOpen.set(false);
  }
}
