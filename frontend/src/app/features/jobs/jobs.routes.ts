import { Routes } from '@angular/router';

export const JOBS_ROUTES: Routes = [
  {
    path: '',
    data: { allowAll: true },
    loadComponent: () => import('./jobs-page').then((m) => m.JobsPage),
  },
];
