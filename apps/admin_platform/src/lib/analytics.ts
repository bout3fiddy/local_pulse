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

export interface ContentEventMetadata {
  title?: string | null;
  description?: string | null;
  event_datetime?: string | null;
  event_datetimes?: string[] | null;
  location?: string | null;
  event_page_url?: string | null;
  website_url?: string | null;
  ticketing_url?: string | null;
  user_provided_url?: string | null;
  poster_text?: string | null;
  poster_status?: string | null;
  overall_theme?: string | null;
  visual_style?: string | null;
  atmosphere?: string | null;
  region?: string | null;
  is_cancelled?: boolean;
  is_sold_out?: boolean;
  is_postponed?: boolean;
}

export interface ContentDailyPoint extends ContentEventMetadata {
  day: string;
  poster_id: string;
  views: number;
  likes: number;
  view_to_like_rate: number;
  unique_viewers: number;
}

export interface ContentTopPosterPoint extends ContentEventMetadata {
  week_start: string;
  poster_id: string;
  views: number;
  likes: number;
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
  engagement_by_weekday?: {
    weekday: number;
    active_users: number;
    engagements: number;
  }[];
  engagement_by_hour?: {
    hour: number;
    active_users: number;
    engagements: number;
  }[];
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
  top_posters: ContentTopPosterPoint[];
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

export type SentryIssueLevel = 'fatal' | 'error' | 'warning' | 'info';

export interface SentryIssue {
  day: string;
  issue_id: string;
  project_slug: string;
  title: string;
  count: number;
  first_seen?: string | null;
  last_seen?: string | null;
  is_unresolved: boolean;
  // Enhanced fields for better dashboard UX
  permalink?: string | null;  // Direct link to issue in Sentry
  short_id?: string | null;   // Human-readable ID (e.g., PROJECT-123)
  level?: SentryIssueLevel | null;  // Severity: fatal, error, warning, info
  culprit?: string | null;    // Function/location causing the error
  platform?: string | null;   // python, javascript, etc.
  user_count?: number;        // Number of affected users
  type?: string | null;       // Issue type: error, csp, etc.
}

export interface ReliabilityResponse {
  series: {
    day: string;
    error_events_count: number;
    transaction_events_count: number;
  }[];
  top_issues: SentryIssue[];
  latest_day?: string | null;
  latest_errors: number;
  latest_transactions: number;
}

export interface CostsResponse {
  series: {
    day: string;
    cost_usd: number;
    dau: number;
    cost_per_dau: number;
  }[];
  series_by_type: {
    day: string;
    dau: number;
    dev_cost_usd: number;
    infra_cost_usd: number;
    other_cost_usd: number;
  }[];
  breakdown: {
    day: string;
    vendor: string;
    service: string;
    cost_usd: number;
    currency: string;
    metadata?: Record<string, unknown>;
  }[];
  openrouter_usage: {
    day: string;
    model: string;
    requests: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    cost_usd: number;
    cache_hit_rate: number;
  }[];
  openrouter_calls: {
    created_at: string;
    model?: string | null;
    operation?: string | null;
    stage?: string | null;
    tokens_input: number;
    tokens_output: number;
    cost_usd: number;
    duration_ms?: number | null;
    success: boolean;
    error_message?: string | null;
    poster_id?: string | null;
    run_id?: string | null;
  }[];
  gcp_export_preview: {
    day: string;
    gcp_service: string;
    sku: string;
    project_id: string;
    cost_usd: number;
    credits_usd: number;
    currency: string;
  }[];
  latest_day?: string | null;
}

export interface AcquisitionResponse {
  series: {
    day: string;
    sessions: number;
    active_users: number;
    new_users: number;
    engaged_sessions: number;
    avg_session_duration: number;
  }[];
  top_channels: {
    day: string;
    source: string;
    medium: string;
    campaign: string;
    sessions: number;
    active_users: number;
    new_users: number;
    engaged_sessions: number;
    avg_session_duration: number;
  }[];
  geo_device: {
    day: string;
    country: string;
    region: string;
    device_category: string;
    sessions: number;
    active_users: number;
  }[];
  latest_day?: string | null;
}

export interface DatabaseTableStat {
  schema: string;
  table: string;
  size_bytes: number;
  table_bytes: number;
  index_bytes: number;
  row_estimate: number;
}

export interface DatabaseCategoryStat {
  name: string;
  table_count: number;
  size_bytes: number;
  row_estimate: number;
}

export interface StorageBucketStat {
  bucket_id: string;
  object_count: number;
  size_bytes: number;
}

export interface DatabaseSummaryResponse {
  generated_at: string;
  database: {
    size_bytes: number;
    wal_size_bytes?: number | null;
    disk_usage_bytes?: number | null;
    table_count: number;
  };
  limits: {
    plan: string;
    database_limit_bytes?: number | null;
    storage_limit_bytes?: number | null;
    source?: string | null;
  };
  categories: DatabaseCategoryStat[];
  largest_tables: DatabaseTableStat[];
  empty_tables: DatabaseTableStat[];
  storage_buckets: StorageBucketStat[];
}

export interface ExternalIngestResponse {
  status: 'success' | 'failed';
  day?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  result?: Record<string, number>;
  error_message?: string | null;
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

export async function fetchReliability(
  days = 30,
  limit = 20
): Promise<ReliabilityResponse> {
  return apiGet<ReliabilityResponse>(
    `/api/analytics/reliability?days=${days}&limit=${limit}`,
    getToken()
  );
}

export async function fetchCosts(
  days = 30,
  limit = 50,
  options?: { gcpPreviewDays?: number; openrouterPreviewDays?: number }
): Promise<CostsResponse> {
  const params = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });
  if (options?.gcpPreviewDays) {
    params.set('gcp_preview_days', String(options.gcpPreviewDays));
  }
  if (options?.openrouterPreviewDays) {
    params.set('openrouter_preview_days', String(options.openrouterPreviewDays));
  }
  return apiGet<CostsResponse>(`/api/analytics/costs?${params.toString()}`, getToken());
}

export async function fetchAcquisition(
  days = 30,
  limit = 50
): Promise<AcquisitionResponse> {
  return apiGet<AcquisitionResponse>(
    `/api/analytics/acquisition?days=${days}&limit=${limit}`,
    getToken()
  );
}

export async function fetchDatabaseSummary(force = false): Promise<DatabaseSummaryResponse> {
  const suffix = force ? '?force=true' : '';
  return apiGet<DatabaseSummaryResponse>(`/api/analytics/database/summary${suffix}`, getToken());
}

export async function fetchSyncStatus(): Promise<AnalyticsSyncResponse> {
  return apiGet<AnalyticsSyncResponse>('/api/analytics/sync', getToken());
}

export async function triggerSync(): Promise<AnalyticsSyncResponse> {
  return apiPost<AnalyticsSyncResponse>('/api/analytics/sync', getToken());
}

export async function triggerExternalIngest(
  day?: string
): Promise<ExternalIngestResponse> {
  const suffix = day ? `?day=${day}` : '';
  return apiPost<ExternalIngestResponse>(`/api/analytics/ingest${suffix}`, getToken());
}

// Sentry Issue Trace types
export interface StacktraceFrame {
  filename: string;
  function: string;
  lineno?: number | null;
  colno?: number | null;
  context_line?: string | null;
  pre_context: string[];
  post_context: string[];
  in_app: boolean;
}

export interface ExceptionValue {
  type: string;
  value: string;
  frames: StacktraceFrame[];
}

export interface SentryIssueTraceResponse {
  issue_id: string;
  event_id: string;
  title: string;
  message?: string | null;
  platform?: string | null;
  timestamp?: string | null;
  exceptions: ExceptionValue[];
  tags: Record<string, string>;
  contexts: Record<string, unknown>;
}

export async function fetchSentryIssueTrace(
  issueId: string
): Promise<SentryIssueTraceResponse> {
  return apiGet<SentryIssueTraceResponse>(
    `/api/analytics/sentry/issue/${issueId}/trace`,
    getToken()
  );
}
