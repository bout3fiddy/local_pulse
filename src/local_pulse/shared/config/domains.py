"""Typed domain configuration models.

Each model represents a scoped configuration surface that composition roots
build once and inject into downstream modules.  Leaf code should depend on
these types — not on the monolithic ``Settings`` class or ``SettingsProxy``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class RuntimeSettingsDomain(BaseModel):
    app_name: str
    environment: str
    local_mode: bool
    debug: bool
    visual_test_mode: bool
    allow_local_urls: bool
    sentry_release: str | None
    host_override: str | None
    port_override: int | None


class ServiceUrlsDomain(BaseModel):
    site_url: str
    ingestion_api_url: str
    ingestion_path_prefix: str
    frontend_dist_dir: str


class ConsentCookieDomain(BaseModel):
    consent_cookie_name: str
    consent_cookie_max_age_seconds: int
    consent_cookie_samesite: Literal["lax", "strict", "none"]
    consent_cookie_secure: bool
    consent_cookie_domain: str | None
    consent_cookie_path: str


class AnalyticsDomain(BaseModel):
    analytics_raw_retention_days: int
    analytics_dashboard_min_days: int
    analytics_dashboard_max_days: int
    analytics_churn_window_max_days: int
    analytics_rollup_days_back: int
    analytics_sync_stale_minutes: int
    analytics_top_queries_limit: int
    analytics_top_posters_limit: int
    analytics_rollup_retention_days: int
    analytics_user_day_retention_days: int
    analytics_time_zone: str
    sentry_api_base_url: str
    sentry_org_slug: str
    sentry_project_slug: str
    sentry_api_token: str | None
    analytics_sentry_top_issues_limit: int
    gcp_billing_project_id: str
    gcp_billing_dataset: str
    gcp_billing_table: str
    gcp_billing_account_id: str
    gcp_billing_access_token: str | None
    ga4_api_base_url: str
    ga4_property_id: str
    ga4_access_token: str | None


class ExternalApiDomain(BaseModel):
    google_places_api_url: str
    google_places_autocomplete_api_url: str
    openrouter_api_url: str
    ecb_fx_rates_url: str
    spotify_web_base_url: str
    spotify_embed_base_url: str
    spotify_api_base_url: str
    spotify_oauth_url: str
    soundcloud_web_base_url: str
    soundcloud_api_base_url: str
    soundcloud_oauth_url: str
    soundcloud_oembed_url: str
    google_maps_base_url: str
    google_maps_search_base_url: str
    google_maps_api_base_url: str
    wikipedia_api_url: str


class StorageDomain(BaseModel):
    poster_storage_dir: str
    storage_dir: str
    s3_bucket_name: str | None
    r2_account_id: str | None
    r2_access_key_id: str | None
    r2_secret_access_key: str | None
    r2_bucket_name: str | None
    r2_public_url: str | None


class SupabaseDomain(BaseModel):
    supabase_url: str | None
    supabase_browser_url: str | None
    database_url: str | None
    supabase_publishable_key: str | None
    supabase_secret_key: str | None
    supabase_storage_bucket: str | None
    supabase_storage_cache_control_seconds: int


class EnrichmentDomain(BaseModel):
    openrouter_api_key: str | None
    openrouter_analytics_api_key: str | None
    openrouter_analytics_base_url: str
    openrouter_analytics_days: int
    text_model: str | None
    scraper_model: str | None
    matcher_model: str | None
    multimodal_model: str | None
    compiler_max_tokens: int
    scraper_max_tokens: int
    vision_max_tokens: int
    openrouter_max_retries: int
    openrouter_retry_backoff_base_seconds: float
    openrouter_retry_backoff_max_seconds: float
    google_places_api_key: str | None
    spotify_client_id: str | None
    spotify_client_secret: str | None
    soundcloud_client_id: str | None
    soundcloud_client_secret: str | None
    spotify_timeout_seconds: int
    soundcloud_timeout_seconds: int
    website_metadata_timeout_seconds: float
    wikipedia_timeout_seconds: float
    batch_size: int
    polling_interval_seconds: int


class DedupeDomain(BaseModel):
    dedup_strong_match_threshold: float
    dedup_max_candidates: int
    dedup_date_window_hours: int


class LocaleDomain(BaseModel):
    default_timezone: str
    default_region: str | None
    default_currency: str
    fixed_cost_openai_codex_monthly_eur: float
    fixed_cost_cursor_bugbot_monthly_usd: float


class AuthDomain(BaseModel):
    auth_bypass: bool
    auth_bypass_in_tests: bool
    auth_bypass_user_email: str
    auth_bypass_user_id: str
    auth_bypass_token: str
    workos_api_key: str | None
    workos_client_id: str | None
    workos_cookie_password: str | None
    workos_redirect_uri: str | None


class MediaDomain(BaseModel):
    avatar_bucket_name: str
    avatar_storage_prefix: str
    drafts_bucket_name: str
    max_poster_media_files: int
    max_poster_video_files: int
    max_video_upload_bytes: int
    video_transcode_max_width: int
    video_transcode_max_height: int
    video_transcode_crf: int
    video_transcode_preset: str
    video_transcode_audio_bitrate: str
    video_poster_frame_offset_seconds: float
    poster_media_prefix: str
    ffmpeg_path: str
    ffprobe_path: str


class SettingsDomains(BaseModel):
    runtime: RuntimeSettingsDomain
    urls: ServiceUrlsDomain
    consent_cookie: ConsentCookieDomain
    analytics: AnalyticsDomain
    external_apis: ExternalApiDomain
    storage: StorageDomain
    supabase: SupabaseDomain
    enrichment: EnrichmentDomain
    dedupe: DedupeDomain
    locale: LocaleDomain
    auth: AuthDomain
    media: MediaDomain
