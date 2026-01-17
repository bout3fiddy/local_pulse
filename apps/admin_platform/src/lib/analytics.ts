import { apiGet, apiPost } from '@/lib/api';
import { getAccessToken } from '@/stores/adminAuth';

export interface DailyEngagementPoint {
  day: string;
  active_users: number;
  searches: number;
  views: number;
  likes: number;
  total_searches: number;
  zero_result_searches: number;
}

export interface WeeklyActivePoint {
  day: string;
  wau: number;
}

export interface OverviewResponse {
  mau: number;
  churned_users: number;
  retention_d7: number;
  dau_series: DailyEngagementPoint[];
}

export interface EngagementResponse {
  series: DailyEngagementPoint[];
  wau_series: WeeklyActivePoint[];
  mau: number;
}

export interface SearchQualityResponse {
  daily: DailyEngagementPoint[];
  top_queries: {
    day: string;
    query: string;
    search_count: number;
    unique_searchers: number;
  }[];
}

export interface ContentResponse {
  top_posters: {
    week_start: string;
    poster_id: string;
    views: number;
    likes: number;
    unique_viewers: number;
  }[];
}

export interface FunnelResponse {
  search_view_like: {
    searched: number;
    viewed: number;
    liked: number;
  };
  upload: {
    started: number;
    completed: number;
  };
}

export interface RetentionResponse {
  cohorts: {
    cohort_day: string;
    cohort_size: number;
    d1: number;
    d7: number;
    d30: number;
  }[];
}

export interface ChurnResponse {
  churned_users: number;
  window_days: number;
}

export interface AnalyticsSummaryResponse {
  window_days: number;
  latest_day?: string | null;
  dau: number;
  wau: number;
  mau: number;
  churned_users: number;
  retention_d7: number;
  top_queries: SearchQualityResponse['top_queries'];
  top_posters: ContentResponse['top_posters'];
}

export interface AnalyticsSyncResponse {
  status: 'idle' | 'running' | 'success' | 'failed';
  started_at?: string | null;
  finished_at?: string | null;
  last_success_at?: string | null;
  requested_by?: string | null;
  error_message?: string | null;
  rollup_result?: {
    daily_rows: number;
    top_queries_rows: number;
    top_posters_rows: number;
    purged_rows: number;
  } | null;
  parquet_result?: {
    days: string[];
    raw_events_written: number;
    daily_rollups_written: number;
    top_queries_written: number;
    top_posters_written: number;
  } | null;
}

function getToken(): string | null {
  return getAccessToken();
}

export async function fetchOverview(days = 30): Promise<OverviewResponse> {
  return apiGet<OverviewResponse>(`/api/analytics/overview?days=${days}`, getToken());
}

export async function fetchEngagement(days = 30): Promise<EngagementResponse> {
  return apiGet<EngagementResponse>(`/api/analytics/engagement?days=${days}`, getToken());
}

export async function fetchSearchQuality(days = 30): Promise<SearchQualityResponse> {
  return apiGet<SearchQualityResponse>(
    `/api/analytics/search-quality?days=${days}`,
    getToken()
  );
}

export async function fetchContent(): Promise<ContentResponse> {
  return apiGet<ContentResponse>('/api/analytics/content', getToken());
}

export async function fetchFunnels(days = 30): Promise<FunnelResponse> {
  return apiGet<FunnelResponse>(`/api/analytics/funnels?days=${days}`, getToken());
}

export async function fetchRetention(days = 30): Promise<RetentionResponse> {
  return apiGet<RetentionResponse>(`/api/analytics/retention?days=${days}`, getToken());
}

export async function fetchChurn(windowDays = 7): Promise<ChurnResponse> {
  return apiGet<ChurnResponse>(`/api/analytics/churn?window_days=${windowDays}`, getToken());
}

export async function fetchSummary(days = 30): Promise<AnalyticsSummaryResponse> {
  return apiGet<AnalyticsSummaryResponse>(`/api/analytics/summary?days=${days}`, getToken());
}

export async function fetchSyncStatus(): Promise<AnalyticsSyncResponse> {
  return apiGet<AnalyticsSyncResponse>('/api/analytics/sync', getToken());
}

export async function triggerSync(): Promise<AnalyticsSyncResponse> {
  return apiPost<AnalyticsSyncResponse>('/api/analytics/sync', getToken());
}
