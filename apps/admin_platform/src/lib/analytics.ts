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

export interface SessionRollupPoint {
  day: string;
  sessions: number;
  avg_session_length_sec: number;
  p50_session_length_sec: number;
  actions_per_session: number;
  searches_per_session: number;
  views_per_session: number;
  view_to_like_rate: number;
}

export interface SearchQualityPoint {
  day: string;
  total_searches: number;
  zero_result_rate: number;
  error_rate: number;
  search_to_view_conversion: number;
  search_repeats_rate: number;
  time_to_first_view_p50: number;
}

export interface SearchSatisfactionPoint {
  day: string;
  searches_count: number;
  views_within_10m: number;
  likes_within_10m: number;
  satisfaction_score: number;
}

export interface ContentDailyPoint {
  day: string;
  poster_id: string;
  views: number;
  likes: number;
  view_to_like_rate: number;
  unique_viewers: number;
}

export interface ChurnBreakdownPoint {
  day: string;
  churn_window_days: number;
  last_event_name: string;
  last_route: string;
  count_users: number;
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
  session_series: SessionRollupPoint[];
}

export interface SearchQualityResponse {
  quality_daily: SearchQualityPoint[];
  satisfaction_daily: SearchSatisfactionPoint[];
  top_queries: {
    day: string;
    query: string;
    search_count: number;
    unique_searchers: number;
  }[];
}

export interface ContentResponse {
  day: string | null;
  daily: ContentDailyPoint[];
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

export interface ChurnBreakdownResponse {
  day: string | null;
  window_days: number;
  breakdown: ChurnBreakdownPoint[];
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
    session_rows: number;
    user_day_rows: number;
    churn_breakdown_rows: number;
    search_quality_rows: number;
    search_satisfaction_rows: number;
    content_rows: number;
    purged_rows: number;
    rollup_purged_rows: number;
    user_day_purged_rows: number;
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

export async function fetchContent(options?: { day?: string; limit?: number }): Promise<ContentResponse> {
  const params = new URLSearchParams();
  if (options?.day) params.set('day', options.day);
  if (options?.limit) params.set('limit', String(options.limit));
  const suffix = params.toString();
  return apiGet<ContentResponse>(
    `/api/analytics/content${suffix ? `?${suffix}` : ''}`,
    getToken()
  );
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

export async function fetchChurnBreakdown(
  windowDays = 7,
  day?: string,
  limit = 25
): Promise<ChurnBreakdownResponse> {
  const params = new URLSearchParams({
    window_days: String(windowDays),
    limit: String(limit),
  });
  if (day) params.set('day', day);
  return apiGet<ChurnBreakdownResponse>(
    `/api/analytics/churn-breakdown?${params.toString()}`,
    getToken()
  );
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
