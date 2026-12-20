import { HttpClient, HttpContext, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { ERROR_IS_HANDLED, NOT_FOUND_IS_HANDLED } from '../error-interceptor';
import type { components, paths } from './schema';

type Schemas = components['schemas'];

export type Account = Schemas['AccountOut'];
export type AccountPage = Schemas['Page_AccountOut_'];
export type Kpis = Schemas['KpisOut'];
export type Campaign = Schemas['CampaignOut'];
export type CampaignPage = Schemas['Page_CampaignRowOut_'];
export type Series = Schemas['SeriesOut'];
export type Metric = Schemas['Metric'];
export type AlertPage = Schemas['Page_AlertListItem_'];
export type AlertDetail = Schemas['AlertDetail'];
export type AlertStatusChange = Schemas['StatusChangeRequest'];
export type BulkStatusRequest = Schemas['BulkStatusRequest'];
export type BulkStatusResult = Schemas['BulkStatusResponse'];
export type Mute = Schemas['MuteOut'];
export type MuteDays = Schemas['MuteCreate']['days'];
export type NotificationItem = Schemas['NotificationItem'];
export type NotificationPage = Schemas['Page_NotificationItem_'];
export type Settings = Schemas['SettingsOut'];
export type SettingsRequest = Schemas['SettingsIn'];
export type SettingsHistoryPage = Schemas['Page_SettingsHistoryItem_'];
export type JobRun = Schemas['JobRunItem'];
export type JobRunDetail = Schemas['JobRunDetail'];
export type JobRunPage = Schemas['Page_JobRunItem_'];
export type DataStatus = Schemas['StatusOut'];
export type AlertQuery = NonNullable<paths['/api/v1/alerts']['get']['parameters']['query']>;

/** Optional date range (YYYY-MM-DD, inclusive); omitted bounds use the API defaults. */
export interface DateRangeQuery {
  from?: string;
  to?: string;
}

const BASE = '/api/v1';
/** Detail pages show a not-found page themselves, so a 404 should not also toast. */
const DETAIL_CONTEXT = new HttpContext().set(NOT_FOUND_IS_HANDLED, true);

/** The caller shows its own message when the request fails, so no generic toast as well. */
const OWN_ERROR_CONTEXT = new HttpContext().set(ERROR_IS_HANDLED, true);

type ParamValue =
  string | number | boolean | readonly (string | number | boolean)[] | null | undefined;

function toParams(values: Record<string, ParamValue>): HttpParams {
  let params = new HttpParams();
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === null) continue;
    for (const item of Array.isArray(value) ? value : [value]) {
      params = params.append(key, String(item));
    }
  }
  return params;
}

@Injectable({ providedIn: 'root' })
export class ApiClient {
  private readonly http = inject(HttpClient);

  getAccounts(): Observable<AccountPage> {
    return this.http.get<AccountPage>(`${BASE}/accounts`, { params: toParams({ page_size: 100 }) });
  }

  getAccount(id: string): Observable<Account> {
    return this.http.get<Account>(`${BASE}/accounts/${id}`);
  }

  getKpis(id: string, range: DateRangeQuery = {}): Observable<Kpis> {
    return this.http.get<Kpis>(`${BASE}/accounts/${id}/kpis`, { params: toParams({ ...range }) });
  }

  getCampaigns(id: string, range: DateRangeQuery = {}): Observable<CampaignPage> {
    return this.http.get<CampaignPage>(`${BASE}/accounts/${id}/campaigns`, {
      params: toParams({ ...range, page_size: 100 }),
    });
  }

  getCampaign(id: string): Observable<Campaign> {
    return this.http.get<Campaign>(`${BASE}/campaigns/${id}`, { context: DETAIL_CONTEXT });
  }

  getSeries(id: string, metric: Metric, range: DateRangeQuery = {}): Observable<Series> {
    return this.http.get<Series>(`${BASE}/campaigns/${id}/series`, {
      params: toParams({ metric, ...range }),
    });
  }

  getAlerts(query: AlertQuery = {}): Observable<AlertPage> {
    return this.http.get<AlertPage>(`${BASE}/alerts`, { params: toParams({ ...query }) });
  }

  getAlert(id: string): Observable<AlertDetail> {
    return this.http.get<AlertDetail>(`${BASE}/alerts/${id}`, { context: DETAIL_CONTEXT });
  }

  changeAlertStatus(id: string, change: AlertStatusChange): Observable<AlertDetail> {
    return this.http.patch<AlertDetail>(`${BASE}/alerts/${id}`, change, {
      context: OWN_ERROR_CONTEXT,
    });
  }

  bulkAlertStatus(request: BulkStatusRequest): Observable<BulkStatusResult> {
    return this.http.post<BulkStatusResult>(`${BASE}/alerts/bulk-status`, request, {
      context: OWN_ERROR_CONTEXT,
    });
  }

  muteCampaign(id: string, days: MuteDays, reason?: string): Observable<Mute> {
    return this.http.post<Mute>(
      `${BASE}/campaigns/${id}/mutes`,
      { days, reason: reason || null },
      { context: OWN_ERROR_CONTEXT },
    );
  }

  endMute(campaignId: string, muteId: string): Observable<void> {
    return this.http.delete<void>(`${BASE}/campaigns/${campaignId}/mutes/${muteId}`, {
      context: OWN_ERROR_CONTEXT,
    });
  }

  getNotifications(query: { unread?: boolean; page?: number } = {}): Observable<NotificationPage> {
    return this.http.get<NotificationPage>(`${BASE}/notifications`, {
      params: toParams({ ...query }),
    });
  }

  getUnreadCount(): Observable<{ count: number }> {
    return this.http.get<{ count: number }>(`${BASE}/notifications/unread-count`);
  }

  markNotificationRead(id: string): Observable<void> {
    return this.http.post<void>(`${BASE}/notifications/${id}/read`, null);
  }

  /** Is the data fresh? The banner shows its own state, so a failure here stays quiet. */
  getStatus(): Observable<DataStatus> {
    return this.http.get<DataStatus>(`${BASE}/status`, { context: OWN_ERROR_CONTEXT });
  }

  getJobRuns(query: { page?: number; page_size?: number } = {}): Observable<JobRunPage> {
    return this.http.get<JobRunPage>(`${BASE}/job-runs`, { params: toParams({ ...query }) });
  }

  getJobRun(id: string): Observable<JobRunDetail> {
    return this.http.get<JobRunDetail>(`${BASE}/job-runs/${id}`, { context: OWN_ERROR_CONTEXT });
  }

  getSettings(accountId: string): Observable<Settings> {
    return this.http.get<Settings>(`${BASE}/accounts/${accountId}/settings`);
  }

  /** The page shows 422 field errors and any other failure itself. */
  putSettings(accountId: string, body: SettingsRequest): Observable<Settings> {
    return this.http.put<Settings>(`${BASE}/accounts/${accountId}/settings`, body, {
      context: OWN_ERROR_CONTEXT,
    });
  }

  getSettingsHistory(accountId: string, page = 1): Observable<SettingsHistoryPage> {
    return this.http.get<SettingsHistoryPage>(`${BASE}/accounts/${accountId}/settings/history`, {
      params: toParams({ page }),
    });
  }
}
