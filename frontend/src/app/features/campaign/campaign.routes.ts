import { Routes } from '@angular/router';

export const CAMPAIGN_ROUTES: Routes = [
  {
    path: ':id',
    loadComponent: () => import('./campaign-page').then((m) => m.CampaignPage),
  },
];
