import { Routes } from '@angular/router';

export const ALERTS_ROUTES: Routes = [
  {
    path: '',
    data: { allowAll: true },
    loadComponent: () => import('./alert-list-page').then((m) => m.AlertListPage),
  },
  {
    path: ':id',
    loadComponent: () => import('./alert-detail-page').then((m) => m.AlertDetailPage),
  },
];
