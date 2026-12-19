import { Routes } from '@angular/router';
import { AppShell } from './core/layout/app-shell';

export const routes: Routes = [
  {
    path: '',
    component: AppShell,
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'overview' },
      {
        path: 'overview',
        loadComponent: () =>
          import('./features/overview/overview-page').then((m) => m.OverviewPage),
      },
      {
        path: 'alerts',
        data: { allowAll: true },
        loadComponent: () =>
          import('./features/alerts/alerts-placeholder').then((m) => m.AlertsPlaceholder),
      },
    ],
  },
];
