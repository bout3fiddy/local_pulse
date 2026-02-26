"""
Shared settings for all Local Pulse Python services.

Centralizes environment variables, defaults, and limits in one place so callers
can import a single settings object instead of scattered os.getenv() calls.
"""

from __future__ import annotations

import os
import sys
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from local_pulse.shared.gcp_secrets import get_secret

ENV_FILE = None if "pytest" in sys.modules else ".env"

# ---------------------------------------------------------------------------
# Default values (centralized)
# ---------------------------------------------------------------------------

# App identity defaults (non-sensitive).
DEFAULT_APP_NAME = "Local Pulse"
DEFAULT_ENVIRONMENT = "development"
DEFAULT_AUTH_BYPASS_USER_EMAIL = "local-dev@example.com"
DEFAULT_AUTH_BYPASS_USER_ID = "00000000-0000-0000-0000-000000000000"
DEFAULT_AUTH_BYPASS_TOKEN = "local-auth-bypass-token"  # nosec B105

# Local dev URL defaults.
DEFAULT_SITE_URL = "http://localhost:8000"
DEFAULT_INGESTION_API_URL = "http://localhost:8001"

# External API base URLs.
DEFAULT_GOOGLE_PLACES_API_URL = "https://places.googleapis.com/v1/places:searchText"
DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL = "https://places.googleapis.com/v1/places:autocomplete"
DEFAULT_OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_ANALYTICS_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_ANALYTICS_DAYS = 30
DEFAULT_SENTRY_API_BASE_URL = "https://sentry.io/api/0"
DEFAULT_GA4_API_BASE_URL = "https://analyticsdata.googleapis.com/v1beta"
DEFAULT_SPOTIFY_WEB_BASE_URL = "https://open.spotify.com"
DEFAULT_SPOTIFY_EMBED_BASE_URL = "https://open.spotify.com/embed"
DEFAULT_SPOTIFY_API_BASE_URL = "https://api.spotify.com/v1"
DEFAULT_SPOTIFY_OAUTH_URL = "https://accounts.spotify.com/api/token"
DEFAULT_SOUNDCLOUD_WEB_BASE_URL = "https://soundcloud.com"
DEFAULT_SOUNDCLOUD_API_BASE_URL = "https://api.soundcloud.com"
DEFAULT_SOUNDCLOUD_OAUTH_URL = "https://secure.soundcloud.com/oauth/token"
DEFAULT_SOUNDCLOUD_OEMBED_URL = "https://soundcloud.com/oembed"
DEFAULT_GOOGLE_MAPS_BASE_URL = "https://maps.google.com/maps"
DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL = "https://www.google.com/maps/search"
DEFAULT_GOOGLE_MAPS_API_BASE_URL = "https://maps.googleapis.com/maps/api"
DEFAULT_WIKIPEDIA_API_URL = "https://en.wikipedia.org/api/rest_v1/page/summary"
DEFAULT_SUPABASE_MANAGEMENT_API_URL = "https://api.supabase.com"
DEFAULT_ECB_FX_RATES_URL = "https://api.frankfurter.app/latest?from=EUR&to=USD"

# Storage defaults.
DEFAULT_POSTER_STORAGE_DIR_LOCAL = "storage/posters"
DEFAULT_POSTER_STORAGE_DIR_CLOUD = "/app/storage/posters"
DEFAULT_GCS_BUCKET_NAME = "localpulse-posters"
DEFAULT_AVATAR_BUCKET_NAME = "user-avatars"
DEFAULT_AVATAR_STORAGE_PREFIX = "avatars"
DEFAULT_DRAFTS_BUCKET_NAME = "drafts"
DEFAULT_SUPABASE_STORAGE_CACHE_CONTROL_SECONDS = 31_536_000
DEFAULT_SUPABASE_PLAN = "pro"
DEFAULT_FRONTEND_DIST_DIR = "services/public-runtime/dist"
DEFAULT_ADMIN_ANALYTICS_DIST_DIR = "services/admin-platform/dist"
DEFAULT_ANALYTICS_RAW_RETENTION_DAYS = 90
DEFAULT_ANALYTICS_ROLLUP_RETENTION_DAYS = 365
DEFAULT_ANALYTICS_DASHBOARD_MIN_DAYS = 7
DEFAULT_ANALYTICS_DASHBOARD_MAX_DAYS = 90
DEFAULT_ANALYTICS_CHURN_WINDOW_MAX_DAYS = 30
DEFAULT_ANALYTICS_ROLLUP_DAYS_BACK = 30
DEFAULT_ANALYTICS_USER_DAY_RETENTION_DAYS = 90
DEFAULT_ANALYTICS_TOP_QUERIES_LIMIT = 500
DEFAULT_ANALYTICS_TOP_POSTERS_LIMIT = 200
DEFAULT_ANALYTICS_SENTRY_TOP_ISSUES_LIMIT = 20
DEFAULT_ANALYTICS_SYNC_STALE_MINUTES = 30
DEFAULT_MAX_POSTER_MEDIA_FILES = 3
DEFAULT_MAX_POSTER_VIDEO_FILES = 1
DEFAULT_MAX_VIDEO_UPLOAD_BYTES = 50 * 1024 * 1024
DEFAULT_VIDEO_TRANSCODE_MAX_WIDTH = 720
DEFAULT_VIDEO_TRANSCODE_MAX_HEIGHT = 1080
DEFAULT_VIDEO_TRANSCODE_CRF = 28
DEFAULT_VIDEO_TRANSCODE_PRESET = "veryfast"
DEFAULT_VIDEO_TRANSCODE_AUDIO_BITRATE = "128k"
DEFAULT_VIDEO_POSTER_FRAME_OFFSET_SECONDS = 1.0
DEFAULT_POSTER_MEDIA_PREFIX = "media"
DEFAULT_FFMPEG_PATH = "ffmpeg"
DEFAULT_FFPROBE_PATH = "ffprobe"

# Structured dedupe defaults.
DEFAULT_DEDUP_STRONG_MATCH_THRESHOLD = 0.82
DEFAULT_DEDUP_MAX_CANDIDATES = 25
DEFAULT_DEDUP_DATE_WINDOW_HOURS = 48

# Enrichment defaults.
DEFAULT_TEXT_MODEL = "google/gemini-2.5-flash-preview-05-20"
DEFAULT_MULTIMODAL_MODEL = "google/gemini-2.5-flash-lite-preview-09-2025"
DEFAULT_SCRAPER_MODEL = "google/gemini-2.5-flash-lite-preview-09-2025"
DEFAULT_MATCHER_MODEL = "google/gemini-2.5-flash-lite-preview-09-2025"
DEFAULT_BATCH_SIZE = 40
DEFAULT_POLLING_INTERVAL_SECONDS = 60
DEFAULT_SPOTIFY_TIMEOUT_SECONDS = 30
DEFAULT_SOUNDCLOUD_TIMEOUT_SECONDS = 15
DEFAULT_COMPILER_MAX_TOKENS = 3000
DEFAULT_SCRAPER_MAX_TOKENS = 1200
DEFAULT_VISION_MAX_TOKENS = 2500
DEFAULT_WIKIPEDIA_TIMEOUT_SECONDS = 6.0
DEFAULT_WEBSITE_METADATA_TIMEOUT_SECONDS = 6.0

# OpenRouter retry defaults.
DEFAULT_OPENROUTER_MAX_RETRIES = 2
DEFAULT_OPENROUTER_RETRY_BACKOFF_BASE_SECONDS = 0.5
DEFAULT_OPENROUTER_RETRY_BACKOFF_MAX_SECONDS = 4.0

# Pub/Sub defaults.
DEFAULT_GCP_TOPIC = "poster-enrichment"
DEFAULT_PUBSUB_TIMEOUT_SECONDS = 2.0
DEFAULT_ENRICHMENT_POLL_INTERVAL_SECONDS = 0.5
DEFAULT_ENRICHMENT_TIMEOUT_SECONDS = 60.0
DEFAULT_INGESTION_PATH_PREFIX = "/ingestion"

# Other defaults.
DEFAULT_TIMEZONE = "UTC"
DEFAULT_CURRENCY = "USD"
DEFAULT_GCP_PROJECT_ID = "local-dev-project"
DEFAULT_CONSENT_COOKIE_NAME = "localpulse_consent"
DEFAULT_CONSENT_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
DEFAULT_CONSENT_COOKIE_SECURE = True
DEFAULT_CONSENT_COOKIE_PATH = "/"
DEFAULT_ANALYTICS_TIMEZONE = "Europe/Amsterdam"
DEFAULT_ANALYTICS_ADMIN_ALLOWLIST = ""
DEFAULT_SENTRY_ORG_SLUG = "sentry-org-placeholder"
DEFAULT_SENTRY_PROJECT_SLUG = "sentry-project-placeholder"
DEFAULT_SENTRY_API_TOKEN = "sentry-token-placeholder"  # nosec B105
DEFAULT_GCP_BILLING_PROJECT_ID = "gcp-billing-project-placeholder"
DEFAULT_GCP_BILLING_DATASET = "gcp_billing_dataset_placeholder"
DEFAULT_GCP_BILLING_TABLE = "gcp_billing_table_placeholder"
DEFAULT_GCP_BILLING_ACCOUNT_ID = "gcp_billing_account_placeholder"
DEFAULT_GCP_BILLING_ACCESS_TOKEN = "gcp-billing-access-token-placeholder"  # nosec B105
DEFAULT_GA4_PROPERTY_ID = "ga4-property-placeholder"
DEFAULT_GA4_ACCESS_TOKEN = "ga4-access-token-placeholder"  # nosec B105
DEFAULT_FIXED_COST_OPENAI_CODEX_MONTHLY_EUR = 229.0
DEFAULT_FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD = 60.0
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
HOURS_PER_DAY = 24
CONSENT_COOKIE_MAX_AGE_DAYS = 180
DEFAULT_CONSENT_COOKIE_MAX_AGE_SECONDS = (
    SECONDS_PER_MINUTE * MINUTES_PER_HOUR * HOURS_PER_DAY * CONSENT_COOKIE_MAX_AGE_DAYS
)


def _default_poster_storage_dir() -> str:
    """Pick storage dir default based on runtime environment."""
    return (
        DEFAULT_POSTER_STORAGE_DIR_CLOUD
        if os.getenv("K_SERVICE")
        else DEFAULT_POSTER_STORAGE_DIR_LOCAL
    )


def _poster_storage_dir_default() -> str:
    """Resolve poster storage dir with STORAGE_DIR fallback."""
    return (
        os.getenv("POSTER_STORAGE_DIR") or os.getenv("STORAGE_DIR") or _default_poster_storage_dir()
    )


class RuntimeSettingsDomain(BaseModel):
    app_name: str
    environment: str
    cloud_run_service: str | None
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
    admin_analytics_dist_dir: str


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
    analytics_admin_email_allowlist: str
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
    gcs_bucket_name: str | None
    s3_bucket_name: str | None


class SupabaseDomain(BaseModel):
    supabase_url: str | None
    supabase_browser_url: str | None
    supabase_database_url: str | None
    supabase_publishable_key: str | None
    supabase_secret_key: str | None
    supabase_management_api_url: str
    supabase_management_project_ref: str | None
    supabase_management_api_key: str | None
    supabase_storage_bucket: str | None
    supabase_storage_cache_control_seconds: int
    supabase_plan: str
    supabase_database_limit_mb: int | None
    supabase_storage_limit_gb: int | None


class PubSubDomain(BaseModel):
    gcp_project_id_raw: str | None
    enrichment_topic: str
    pubsub_emulator_host: str | None
    pubsub_service_account_email: str | None
    pubsub_audience: str | None
    skip_pubsub_auth: bool
    pubsub_timeout_seconds: float
    enrichment_poll_interval_seconds: float
    enrichment_timeout_seconds: float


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
    pubsub: PubSubDomain
    enrichment: EnrichmentDomain
    dedupe: DedupeDomain
    locale: LocaleDomain
    auth: AuthDomain
    media: MediaDomain


class Settings(BaseSettings):
    """Canonical settings model for all Python services."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, case_sensitive=False, extra="ignore")

    # ---------------------------------------------------------------------
    # Runtime mode
    # ---------------------------------------------------------------------

    app_name: str = Field(
        DEFAULT_APP_NAME,
        description="Human-readable service name (1-64 chars).",
        min_length=1,
        max_length=64,
    )
    environment: str = Field(
        DEFAULT_ENVIRONMENT,
        description="Environment label (development/staging/production).",
        min_length=1,
    )
    cloud_run_service: str | None = Field(
        default=None,
        validation_alias="K_SERVICE",
        description="Cloud Run service name (set automatically in Cloud Run).",
    )
    local_mode: bool = Field(
        default=False,
        description="Enable local-mode shortcuts (bypass auth, use local URLs).",
    )
    debug: bool = Field(
        default=False,
        description="Enable debug logging (avoid in production).",
    )
    visual_test_mode: bool = Field(
        default=False,
        description="Allow running without a database for visual tests only.",
    )
    allow_local_urls: bool = Field(
        default=False,
        description="Allow localhost/LAN URLs in user input (unsafe for prod).",
    )
    sentry_release: str | None = Field(
        default=None,
        description="Optional release tag for Sentry grouping.",
    )

    # ---------------------------------------------------------------------
    # Server binding overrides
    # ---------------------------------------------------------------------

    host_override: str | None = Field(
        default=None,
        validation_alias="HOST",
        description="Optional host override for service bind address.",
    )
    port_override: int | None = Field(
        default=None,
        validation_alias="PORT",
        description="Optional port override for service bind (1-65535).",
        ge=1,
        le=65535,
    )

    # ---------------------------------------------------------------------
    # Core service URLs
    # ---------------------------------------------------------------------

    site_url: str = Field(
        DEFAULT_SITE_URL,
        description="Public site base URL (absolute HTTP/HTTPS URL).",
    )
    ingestion_api_url: str = Field(
        DEFAULT_INGESTION_API_URL,
        description="Ingestion API base URL used by frontend services.",
    )
    ingestion_path_prefix: str = Field(
        DEFAULT_INGESTION_PATH_PREFIX,
        description="Optional path prefix for ingestion routes when behind a proxy.",
        validation_alias=AliasChoices("INGESTION_PATH_PREFIX", "INGESTION_PREFIX"),
    )
    frontend_dist_dir: str = Field(
        DEFAULT_FRONTEND_DIST_DIR,
        description="Filesystem path to built frontend assets (Vite dist).",
        validation_alias=AliasChoices("FRONTEND_DIST_DIR", "FRONTEND_DIST_PATH"),
    )
    admin_analytics_dist_dir: str = Field(
        DEFAULT_ADMIN_ANALYTICS_DIST_DIR,
        description="Filesystem path to built admin analytics assets (Vite dist).",
        validation_alias=AliasChoices("ADMIN_ANALYTICS_DIST_DIR", "ADMIN_ANALYTICS_DIST_PATH"),
    )

    # ---------------------------------------------------------------------
    # Consent cookie configuration
    # ---------------------------------------------------------------------

    consent_cookie_name: str = Field(
        DEFAULT_CONSENT_COOKIE_NAME,
        description="Cookie name used to store consent token.",
        min_length=1,
        max_length=128,
        validation_alias=AliasChoices("CONSENT_COOKIE_NAME", "CONSENT_COOKIE"),
    )
    consent_cookie_max_age_seconds: int = Field(
        DEFAULT_CONSENT_COOKIE_MAX_AGE_SECONDS,
        description="Consent cookie max-age in seconds.",
        gt=0,
        validation_alias="CONSENT_COOKIE_MAX_AGE_SECONDS",
    )
    consent_cookie_samesite: Literal["lax", "strict", "none"] = Field(
        DEFAULT_CONSENT_COOKIE_SAMESITE,
        description="SameSite policy for consent cookie.",
        validation_alias="CONSENT_COOKIE_SAMESITE",
    )
    consent_cookie_secure: bool = Field(
        DEFAULT_CONSENT_COOKIE_SECURE,
        description="Whether the consent cookie is marked Secure.",
        validation_alias="CONSENT_COOKIE_SECURE",
    )
    consent_cookie_domain: str | None = Field(
        default=None,
        description="Optional domain for consent cookie (defaults to host-only).",
        validation_alias="CONSENT_COOKIE_DOMAIN",
    )
    consent_cookie_path: str = Field(
        DEFAULT_CONSENT_COOKIE_PATH,
        description="Path scope for consent cookie.",
        min_length=1,
        validation_alias="CONSENT_COOKIE_PATH",
    )

    # ---------------------------------------------------------------------
    # Analytics platform settings
    # ---------------------------------------------------------------------

    analytics_raw_retention_days: int = Field(
        DEFAULT_ANALYTICS_RAW_RETENTION_DAYS,
        ge=1,
        description="Retention window for raw telemetry (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_RAW_RETENTION_DAYS",
            "ANALYTICS_RAW_RETENTION",
        ),
    )
    analytics_dashboard_min_days: int = Field(
        DEFAULT_ANALYTICS_DASHBOARD_MIN_DAYS,
        ge=1,
        description="Minimum dashboard window (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_DASHBOARD_MIN_DAYS",
            "ANALYTICS_MIN_DAYS",
        ),
    )
    analytics_dashboard_max_days: int = Field(
        DEFAULT_ANALYTICS_DASHBOARD_MAX_DAYS,
        ge=1,
        description="Maximum dashboard window (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_DASHBOARD_MAX_DAYS",
            "ANALYTICS_MAX_DAYS",
        ),
    )
    analytics_churn_window_max_days: int = Field(
        DEFAULT_ANALYTICS_CHURN_WINDOW_MAX_DAYS,
        ge=1,
        description="Maximum churn comparison window (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_CHURN_WINDOW_MAX_DAYS",
            "ANALYTICS_CHURN_MAX_DAYS",
        ),
    )
    analytics_rollup_days_back: int = Field(
        DEFAULT_ANALYTICS_ROLLUP_DAYS_BACK,
        ge=1,
        description="How many days back to recompute analytics rollups.",
        validation_alias=AliasChoices(
            "ANALYTICS_ROLLUP_DAYS_BACK",
            "ANALYTICS_SYNC_DAYS_BACK",
        ),
    )
    analytics_sync_stale_minutes: int = Field(
        DEFAULT_ANALYTICS_SYNC_STALE_MINUTES,
        ge=1,
        description="Minutes after which a running analytics sync is treated as stale.",
        validation_alias=AliasChoices(
            "ANALYTICS_SYNC_STALE_MINUTES",
            "ANALYTICS_SYNC_STALE",
        ),
    )
    analytics_top_queries_limit: int = Field(
        DEFAULT_ANALYTICS_TOP_QUERIES_LIMIT,
        ge=1,
        description="Top query limit for analytics rollups/exports.",
        validation_alias=AliasChoices(
            "ANALYTICS_TOP_QUERIES_LIMIT",
            "ANALYTICS_TOP_QUERIES_MAX",
        ),
    )
    analytics_top_posters_limit: int = Field(
        DEFAULT_ANALYTICS_TOP_POSTERS_LIMIT,
        ge=1,
        description="Top poster limit for analytics rollups/exports.",
        validation_alias=AliasChoices(
            "ANALYTICS_TOP_POSTERS_LIMIT",
            "ANALYTICS_TOP_POSTERS_MAX",
        ),
    )
    analytics_rollup_retention_days: int = Field(
        DEFAULT_ANALYTICS_ROLLUP_RETENTION_DAYS,
        ge=1,
        description="Retention window for rollup tables (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_ROLLUP_RETENTION_DAYS",
            "ANALYTICS_ROLLUP_RETENTION",
        ),
    )
    analytics_user_day_retention_days: int = Field(
        DEFAULT_ANALYTICS_USER_DAY_RETENTION_DAYS,
        ge=1,
        description="Retention window for analytics_user_day (days).",
        validation_alias=AliasChoices(
            "ANALYTICS_USER_DAY_RETENTION_DAYS",
            "ANALYTICS_USER_DAY_RETENTION",
        ),
    )
    analytics_time_zone: str = Field(
        DEFAULT_ANALYTICS_TIMEZONE,
        description="Time zone for analytics display (compute in UTC).",
        validation_alias=AliasChoices("ANALYTICS_TIMEZONE", "ANALYTICS_TIME_ZONE"),
    )
    analytics_admin_email_allowlist: str = Field(
        DEFAULT_ANALYTICS_ADMIN_ALLOWLIST,
        description="Comma-separated list of admin emails allowed to access analytics.",
        validation_alias=AliasChoices("ANALYTICS_ADMIN_ALLOWLIST", "ADMIN_ANALYTICS_ALLOWLIST"),
    )
    sentry_api_base_url: str = Field(
        DEFAULT_SENTRY_API_BASE_URL,
        description="Base URL for Sentry API (no trailing slash).",
        validation_alias=AliasChoices("SENTRY_API_BASE_URL", "SENTRY_BASE_URL"),
    )
    sentry_org_slug: str = Field(
        DEFAULT_SENTRY_ORG_SLUG,
        description="Sentry organization slug.",
        validation_alias=AliasChoices("SENTRY_ORG_SLUG", "SENTRY_ORG"),
    )
    sentry_project_slug: str = Field(
        DEFAULT_SENTRY_PROJECT_SLUG,
        description="Sentry project slug.",
        validation_alias=AliasChoices("SENTRY_PROJECT_SLUG", "SENTRY_PROJECT"),
    )
    sentry_api_token: str | None = Field(
        DEFAULT_SENTRY_API_TOKEN,
        description="Sentry API token (Secret Manager).",
        validation_alias=AliasChoices("SENTRY_API_TOKEN"),
    )
    analytics_sentry_top_issues_limit: int = Field(
        DEFAULT_ANALYTICS_SENTRY_TOP_ISSUES_LIMIT,
        ge=1,
        description="Top issues limit for Sentry daily ingest.",
        validation_alias=AliasChoices(
            "ANALYTICS_SENTRY_TOP_ISSUES_LIMIT",
            "SENTRY_TOP_ISSUES_LIMIT",
        ),
    )
    gcp_billing_project_id: str = Field(
        DEFAULT_GCP_BILLING_PROJECT_ID,
        description="GCP project ID for BigQuery billing export.",
        validation_alias=AliasChoices("GCP_BILLING_PROJECT_ID", "BQ_BILLING_PROJECT_ID"),
    )
    gcp_billing_dataset: str = Field(
        DEFAULT_GCP_BILLING_DATASET,
        description="BigQuery dataset for billing export.",
        validation_alias=AliasChoices("GCP_BILLING_DATASET", "BQ_BILLING_DATASET"),
    )
    gcp_billing_table: str = Field(
        DEFAULT_GCP_BILLING_TABLE,
        description="BigQuery table for billing export.",
        validation_alias=AliasChoices("GCP_BILLING_TABLE", "BQ_BILLING_TABLE"),
    )
    gcp_billing_account_id: str = Field(
        DEFAULT_GCP_BILLING_ACCOUNT_ID,
        description="GCP billing account id for export filtering.",
        validation_alias=AliasChoices("GCP_BILLING_ACCOUNT_ID", "BILLING_ACCOUNT_ID"),
    )
    gcp_billing_access_token: str | None = Field(
        DEFAULT_GCP_BILLING_ACCESS_TOKEN,
        description="Access token for BigQuery API (placeholder until configured).",
        validation_alias=AliasChoices("GCP_BILLING_ACCESS_TOKEN"),
    )
    ga4_api_base_url: str = Field(
        DEFAULT_GA4_API_BASE_URL,
        description="Base URL for GA4 Data API.",
        validation_alias=AliasChoices("GA4_API_BASE_URL", "GA4_BASE_URL"),
    )
    ga4_property_id: str = Field(
        DEFAULT_GA4_PROPERTY_ID,
        description="GA4 property id.",
        validation_alias=AliasChoices("GA4_PROPERTY_ID", "GA4_PROPERTY"),
    )
    ga4_access_token: str | None = Field(
        DEFAULT_GA4_ACCESS_TOKEN,
        description="GA4 Data API access token (placeholder until configured).",
        validation_alias=AliasChoices("GA4_ACCESS_TOKEN"),
    )

    @computed_field
    @property
    def analytics_admin_emails(self) -> list[str]:
        emails = [
            email.strip().lower() for email in self.analytics_admin_email_allowlist.split(",")
        ]
        return [email for email in emails if email]

    # ---------------------------------------------------------------------
    # External API endpoints
    # ---------------------------------------------------------------------

    google_places_api_url: str = Field(
        DEFAULT_GOOGLE_PLACES_API_URL,
        description="Google Places searchText API endpoint.",
    )
    google_places_autocomplete_api_url: str = Field(
        DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL,
        description="Google Places autocomplete API endpoint.",
    )
    openrouter_api_url: str = Field(
        DEFAULT_OPENROUTER_API_URL,
        description="OpenRouter chat completions endpoint.",
    )
    ecb_fx_rates_url: str = Field(
        DEFAULT_ECB_FX_RATES_URL,
        validation_alias="ECB_FX_RATES_URL",
        description="ECB daily FX rates feed for EUR->USD conversions.",
    )
    spotify_web_base_url: str = Field(
        DEFAULT_SPOTIFY_WEB_BASE_URL,
        description="Spotify web base URL used for link generation.",
    )
    spotify_embed_base_url: str = Field(
        DEFAULT_SPOTIFY_EMBED_BASE_URL,
        description="Spotify embed base URL used for iframe embeds.",
    )
    spotify_api_base_url: str = Field(
        DEFAULT_SPOTIFY_API_BASE_URL,
        description="Spotify API base URL for data requests.",
        validation_alias="SPOTIFY_API_BASE_URL",
    )
    spotify_oauth_url: str = Field(
        DEFAULT_SPOTIFY_OAUTH_URL,
        description="Spotify OAuth token endpoint URL.",
        validation_alias="SPOTIFY_OAUTH_URL",
    )
    soundcloud_web_base_url: str = Field(
        DEFAULT_SOUNDCLOUD_WEB_BASE_URL,
        description="SoundCloud web base URL used for link generation.",
    )
    soundcloud_api_base_url: str = Field(
        DEFAULT_SOUNDCLOUD_API_BASE_URL,
        description="SoundCloud API base URL.",
    )
    soundcloud_oauth_url: str = Field(
        DEFAULT_SOUNDCLOUD_OAUTH_URL,
        description="SoundCloud OAuth token endpoint URL.",
    )
    soundcloud_oembed_url: str = Field(
        DEFAULT_SOUNDCLOUD_OEMBED_URL,
        description="SoundCloud oEmbed endpoint URL.",
    )
    google_maps_base_url: str = Field(
        DEFAULT_GOOGLE_MAPS_BASE_URL,
        description="Google Maps base URL used for link generation.",
    )
    google_maps_search_base_url: str = Field(
        DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL,
        description="Google Maps search base URL used for place links.",
    )
    google_maps_api_base_url: str = Field(
        DEFAULT_GOOGLE_MAPS_API_BASE_URL,
        description="Google Maps API base URL for static maps/requests.",
    )
    wikipedia_api_url: str = Field(
        DEFAULT_WIKIPEDIA_API_URL,
        description="Wikipedia REST summary API base URL.",
        validation_alias="WIKIPEDIA_API_URL",
    )

    # ---------------------------------------------------------------------
    # Storage configuration
    # ---------------------------------------------------------------------

    poster_storage_dir: str = Field(
        default_factory=_poster_storage_dir_default,
        description="Local poster storage directory (absolute or relative path).",
    )
    storage_dir: str = Field(
        default_factory=_default_poster_storage_dir,
        description="Generic storage directory for enrichment worker (path).",
    )
    gcs_bucket_name: str | None = Field(
        default=None,
        description="GCS bucket name for poster storage (3-63 chars).",
        min_length=3,
        max_length=63,
    )
    s3_bucket_name: str | None = Field(
        default=None,
        validation_alias="S3_BUCKET",
        description="Optional S3 bucket name for storage backend.",
    )

    # ---------------------------------------------------------------------
    # Supabase configuration
    # ---------------------------------------------------------------------

    supabase_url: str | None = Field(
        default_factory=lambda: get_secret("SUPABASE_URL"),
        description="Supabase project URL (required for Supabase client).",
    )
    supabase_browser_url: str | None = Field(
        default=None,
        description="Browser-safe Supabase URL (falls back to SUPABASE_URL).",
    )
    supabase_database_url: str | None = Field(
        default_factory=lambda: get_secret("SUPABASE_DATABASE_URL"),
        description="Supabase Postgres connection string.",
    )
    supabase_publishable_key: str | None = Field(
        default_factory=lambda: get_secret("SUPABASE_PUBLISHABLE_KEY"),
        description="Supabase anon/public key used by frontend.",
    )
    supabase_secret_key: str | None = Field(
        default_factory=lambda: get_secret("SUPABASE_SECRET_KEY"),
        description="Supabase service role key used by backend.",
    )
    supabase_management_api_url: str = Field(
        DEFAULT_SUPABASE_MANAGEMENT_API_URL,
        validation_alias="SUPABASE_MANAGEMENT_API_URL",
        description="Supabase Management API base URL.",
    )
    supabase_management_project_ref: str | None = Field(
        default=None,
        validation_alias="SUPABASE_MANAGEMENT_PROJECT_REF",
        description="Supabase project ref for Management API billing lookups.",
    )
    supabase_management_api_key: str | None = Field(
        default_factory=lambda: get_secret("SUPABASE_MANAGEMENT_API_KEY"),
        description="Supabase Management API access token.",
    )
    supabase_storage_bucket: str | None = Field(
        default=None,
        description="Supabase Storage bucket name for posters/avatars.",
    )
    supabase_storage_cache_control_seconds: int = Field(
        DEFAULT_SUPABASE_STORAGE_CACHE_CONTROL_SECONDS,
        validation_alias="SUPABASE_STORAGE_CACHE_CONTROL_SECONDS",
        description="Cache-Control max-age (seconds) for Supabase Storage uploads.",
        ge=0,
    )
    supabase_plan: str = Field(
        DEFAULT_SUPABASE_PLAN,
        validation_alias="SUPABASE_PLAN",
        description="Supabase plan for usage defaults (free, pro, team, enterprise).",
    )
    supabase_database_limit_mb: int | None = Field(
        default=None,
        validation_alias="SUPABASE_DATABASE_LIMIT_MB",
        description="Override database disk limit in MB for admin analytics.",
        ge=1,
    )
    supabase_storage_limit_gb: int | None = Field(
        default=None,
        validation_alias="SUPABASE_STORAGE_LIMIT_GB",
        description="Override storage limit in GB for admin analytics.",
        ge=1,
    )

    # ---------------------------------------------------------------------
    # GCP / PubSub configuration
    # ---------------------------------------------------------------------

    gcp_project_id_raw: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "GCP_PROJECT_ID",
            "GCP_PROJECT",
            "GCLOUD_PROJECT",
            "GOOGLE_CLOUD_PROJECT",
        ),
        description="GCP project ID (required in Cloud Run).",
    )
    enrichment_topic: str = Field(
        DEFAULT_GCP_TOPIC,
        description="Pub/Sub topic name for enrichment triggers.",
    )
    pubsub_emulator_host: str | None = Field(
        default=None,
        description="Pub/Sub emulator host (set only for local emulation).",
    )
    pubsub_service_account_email: str | None = Field(
        default=None,
        description="Service account email for Pub/Sub auth (Cloud Run).",
    )
    pubsub_audience: str | None = Field(
        default=None,
        description="OIDC audience for Pub/Sub auth tokens.",
    )
    skip_pubsub_auth: bool = Field(
        default=False,
        description="Skip Pub/Sub auth (local emulator only).",
    )
    pubsub_timeout_seconds: float = Field(
        DEFAULT_PUBSUB_TIMEOUT_SECONDS,
        description="Pub/Sub request timeout in seconds (>0).",
        gt=0,
        validation_alias="PUBSUB_TIMEOUT",
    )
    enrichment_poll_interval_seconds: float = Field(
        DEFAULT_ENRICHMENT_POLL_INTERVAL_SECONDS,
        description="Enrichment poll interval in seconds (>0).",
        gt=0,
        validation_alias="ENRICHMENT_POLL_INTERVAL",
    )
    enrichment_timeout_seconds: float = Field(
        DEFAULT_ENRICHMENT_TIMEOUT_SECONDS,
        description="Enrichment poll timeout in seconds (>0).",
        gt=0,
        validation_alias="ENRICHMENT_TIMEOUT",
    )

    # ---------------------------------------------------------------------
    # Models / enrichment configuration
    # ---------------------------------------------------------------------

    openrouter_api_key: str | None = Field(
        default_factory=lambda: get_secret("OPENROUTER_API_KEY"),
        description="OpenRouter API key for LLM calls.",
    )
    openrouter_analytics_api_key: str | None = Field(
        None,
        description=("OpenRouter provisioning key for activity API (OPENROUTER_PROVISIONING_KEY)."),
        validation_alias="OPENROUTER_PROVISIONING_KEY",
    )
    openrouter_analytics_base_url: str = Field(
        DEFAULT_OPENROUTER_ANALYTICS_BASE_URL,
        description="OpenRouter analytics API base URL.",
        validation_alias=AliasChoices("OPENROUTER_ANALYTICS_BASE_URL", "OPENROUTER_ACTIVITY_URL"),
    )
    openrouter_analytics_days: int = Field(
        DEFAULT_OPENROUTER_ANALYTICS_DAYS,
        ge=1,
        le=30,
        description="Days of OpenRouter activity to ingest (max 30).",
        validation_alias=AliasChoices("OPENROUTER_ANALYTICS_DAYS", "OPENROUTER_ACTIVITY_DAYS"),
    )
    text_model: str | None = Field(
        default_factory=lambda: get_secret("TEXT_MODEL") or DEFAULT_TEXT_MODEL,
        description="Text model for synthesis/compilation.",
    )
    scraper_model: str | None = Field(
        default_factory=lambda: get_secret("SCRAPER_MODEL") or DEFAULT_SCRAPER_MODEL,
        description="Cheap model for scraper consolidation.",
    )
    matcher_model: str | None = Field(
        default_factory=lambda: get_secret("MATCHER_MODEL")
        or get_secret("SELECTOR_MODEL")
        or DEFAULT_MATCHER_MODEL,
        description="Model for context matcher gate (Spotify vs SoundCloud).",
    )
    multimodal_model: str | None = Field(
        default_factory=lambda: get_secret("MULTIMODAL_MODEL") or DEFAULT_MULTIMODAL_MODEL,
        description="Vision model for poster analysis.",
        validation_alias=AliasChoices("MULTIMODAL_MODEL", "VISION_MODEL"),
    )
    compiler_max_tokens: int = Field(
        DEFAULT_COMPILER_MAX_TOKENS,
        description="Max output tokens for compiler LLM calls (>=1).",
        ge=1,
        validation_alias=AliasChoices("COMPILER_MAX_TOKENS", "MAX_COMPILER_TOKENS"),
    )
    scraper_max_tokens: int = Field(
        DEFAULT_SCRAPER_MAX_TOKENS,
        description="Max output tokens for scraper consolidation LLM calls (>=1).",
        ge=1,
        validation_alias=AliasChoices("SCRAPER_MAX_TOKENS", "MAX_SCRAPER_TOKENS"),
    )
    vision_max_tokens: int = Field(
        DEFAULT_VISION_MAX_TOKENS,
        description="Max output tokens for vision LLM calls (>=1).",
        ge=1,
        validation_alias=AliasChoices("VISION_MAX_TOKENS", "MAX_VISION_TOKENS"),
    )
    openrouter_max_retries: int = Field(
        DEFAULT_OPENROUTER_MAX_RETRIES,
        description="Max retries for OpenRouter API calls (>=0).",
        ge=0,
        validation_alias=AliasChoices("OPENROUTER_MAX_RETRIES", "MAX_OPENROUTER_RETRIES"),
    )
    openrouter_retry_backoff_base_seconds: float = Field(
        DEFAULT_OPENROUTER_RETRY_BACKOFF_BASE_SECONDS,
        description="Base backoff seconds for OpenRouter retries (>=0).",
        ge=0,
        validation_alias=AliasChoices(
            "OPENROUTER_RETRY_BACKOFF_BASE_SECONDS", "OPENROUTER_RETRY_BACKOFF_BASE"
        ),
    )
    openrouter_retry_backoff_max_seconds: float = Field(
        DEFAULT_OPENROUTER_RETRY_BACKOFF_MAX_SECONDS,
        description="Max backoff seconds for OpenRouter retries (>=0).",
        ge=0,
        validation_alias=AliasChoices(
            "OPENROUTER_RETRY_BACKOFF_MAX_SECONDS", "OPENROUTER_RETRY_BACKOFF_MAX"
        ),
    )
    google_places_api_key: str | None = Field(
        default_factory=lambda: get_secret("GOOGLE_PLACES_API_KEY"),
        description="Google Places API key for venue enrichment.",
    )
    spotify_client_id: str | None = Field(
        default_factory=lambda: get_secret("SPOTIFY_CLIENT_ID"),
        description="Spotify API client ID for artist enrichment.",
    )
    spotify_client_secret: str | None = Field(
        default_factory=lambda: get_secret("SPOTIFY_CLIENT_SECRET"),
        description="Spotify API client secret for artist enrichment.",
    )
    soundcloud_client_id: str | None = Field(
        default_factory=lambda: get_secret("SOUNDCLOUD_CLIENT_ID"),
        description="SoundCloud API client ID for artist enrichment.",
    )
    soundcloud_client_secret: str | None = Field(
        default_factory=lambda: get_secret("SOUNDCLOUD_CLIENT_SECRET"),
        description="SoundCloud API client secret for artist enrichment.",
    )
    spotify_timeout_seconds: int = Field(
        DEFAULT_SPOTIFY_TIMEOUT_SECONDS,
        description="Spotify API timeout in seconds (>0).",
        gt=0,
    )
    soundcloud_timeout_seconds: int = Field(
        DEFAULT_SOUNDCLOUD_TIMEOUT_SECONDS,
        description="SoundCloud API timeout in seconds (>0).",
        gt=0,
    )
    website_metadata_timeout_seconds: float = Field(
        DEFAULT_WEBSITE_METADATA_TIMEOUT_SECONDS,
        description="Website metadata request timeout in seconds (>0).",
        gt=0,
        validation_alias="WEBSITE_METADATA_TIMEOUT_SECONDS",
    )
    wikipedia_timeout_seconds: float = Field(
        DEFAULT_WIKIPEDIA_TIMEOUT_SECONDS,
        description="Wikipedia summary request timeout in seconds (>0).",
        gt=0,
        validation_alias="WIKIPEDIA_TIMEOUT_SECONDS",
    )
    batch_size: int = Field(
        DEFAULT_BATCH_SIZE,
        description="Batch size for enrichment pipelines (>=1).",
        ge=1,
    )
    polling_interval_seconds: int = Field(
        DEFAULT_POLLING_INTERVAL_SECONDS,
        description="Polling interval for enrichment workers in seconds (>0).",
        gt=0,
        validation_alias="POLLING_INTERVAL",
    )

    # ---------------------------------------------------------------------
    # Structured dedupe parameters
    # ---------------------------------------------------------------------

    dedup_strong_match_threshold: float = Field(
        DEFAULT_DEDUP_STRONG_MATCH_THRESHOLD,
        description="Strong-match threshold for structured dedupe scoring (0.0-1.0).",
        ge=0.0,
        le=1.0,
        validation_alias="DEDUP_STRONG_MATCH_THRESHOLD",
    )
    dedup_max_candidates: int = Field(
        DEFAULT_DEDUP_MAX_CANDIDATES,
        description="Maximum candidate rows evaluated for structured dedupe (>=1).",
        ge=1,
        validation_alias="DEDUP_MAX_CANDIDATES",
    )
    dedup_date_window_hours: int = Field(
        DEFAULT_DEDUP_DATE_WINDOW_HOURS,
        description="Datetime window in hours for structured dedupe candidate filtering (>=0).",
        ge=0,
        validation_alias="DEDUP_DATE_WINDOW_HOURS",
    )

    # ---------------------------------------------------------------------
    # Locale and misc defaults
    # ---------------------------------------------------------------------

    default_timezone: str = Field(
        DEFAULT_TIMEZONE,
        description="Default timezone for date/time operations.",
    )
    default_region: str | None = Field(
        default=None,
        description="Optional fallback region code when location inference fails.",
    )
    default_currency: str = Field(
        DEFAULT_CURRENCY,
        description="Default currency code for pricing (ISO 4217, 3 letters).",
        min_length=3,
        max_length=3,
    )
    fixed_cost_openai_codex_monthly_eur: float = Field(
        DEFAULT_FIXED_COST_OPENAI_CODEX_MONTHLY_EUR,
        validation_alias="FIXED_COST_OPENAI_CODEX_MONTHLY_EUR",
        description="Monthly EUR cost for the OpenAI Codex subscription.",
        ge=0,
    )
    fixed_cost_cursor_bugbot_monthly_usd: float = Field(
        DEFAULT_FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD,
        validation_alias="FIXED_COST_CURSOR_BUGBOT_MONTHLY_USD",
        description="Monthly USD cost for the Cursor Bugbot subscription.",
        ge=0,
    )

    # ---------------------------------------------------------------------
    # Upload/auth configuration
    # ---------------------------------------------------------------------

    auth_bypass: bool = Field(
        default=False,
        description="Bypass auth in local mode only (unsafe; requires LOCAL_MODE=true).",
        validation_alias="AUTH_BYPASS",
    )
    auth_bypass_in_tests: bool = Field(
        default=False,
        description="Allow auth bypass while running tests (unsafe; requires AUTH_BYPASS=true).",
        validation_alias="AUTH_BYPASS_IN_TESTS",
    )
    auth_bypass_user_email: str = Field(
        DEFAULT_AUTH_BYPASS_USER_EMAIL,
        description="Email used for the local auth bypass user.",
        validation_alias="AUTH_BYPASS_USER_EMAIL",
    )
    auth_bypass_user_id: str = Field(
        DEFAULT_AUTH_BYPASS_USER_ID,
        description="User ID used for the local auth bypass user.",
        validation_alias="AUTH_BYPASS_USER_ID",
    )
    auth_bypass_token: str = Field(
        DEFAULT_AUTH_BYPASS_TOKEN,
        description="Bearer token used for local auth bypass.",
        validation_alias="AUTH_BYPASS_TOKEN",
    )

    # ---------------------------------------------------------------------
    # Media buckets
    # ---------------------------------------------------------------------

    avatar_bucket_name: str = Field(
        DEFAULT_AVATAR_BUCKET_NAME,
        description="Supabase bucket name for user avatars.",
    )
    avatar_storage_prefix: str = Field(
        DEFAULT_AVATAR_STORAGE_PREFIX,
        description="Storage prefix for avatar objects.",
    )
    drafts_bucket_name: str = Field(
        DEFAULT_DRAFTS_BUCKET_NAME,
        description="Supabase bucket name for draft posters.",
    )
    max_poster_media_files: int = Field(
        DEFAULT_MAX_POSTER_MEDIA_FILES,
        description="Maximum number of media files allowed per poster upload.",
        ge=1,
        le=10,
    )
    max_poster_video_files: int = Field(
        DEFAULT_MAX_POSTER_VIDEO_FILES,
        description="Maximum number of videos allowed per poster upload.",
        ge=0,
        le=10,
    )
    max_video_upload_bytes: int = Field(
        DEFAULT_MAX_VIDEO_UPLOAD_BYTES,
        description="Maximum size in bytes for uploaded videos.",
        ge=1,
    )
    video_transcode_max_width: int = Field(
        DEFAULT_VIDEO_TRANSCODE_MAX_WIDTH,
        description="Maximum width for transcoded videos.",
        ge=1,
    )
    video_transcode_max_height: int = Field(
        DEFAULT_VIDEO_TRANSCODE_MAX_HEIGHT,
        description="Maximum height for transcoded videos.",
        ge=1,
    )
    video_transcode_crf: int = Field(
        DEFAULT_VIDEO_TRANSCODE_CRF,
        description="CRF quality setting for video transcoding.",
        ge=0,
        le=51,
    )
    video_transcode_preset: str = Field(
        DEFAULT_VIDEO_TRANSCODE_PRESET,
        description="FFmpeg preset for video transcoding speed/quality tradeoff.",
    )
    video_transcode_audio_bitrate: str = Field(
        DEFAULT_VIDEO_TRANSCODE_AUDIO_BITRATE,
        description="Audio bitrate for transcoded videos (ffmpeg format).",
    )
    video_poster_frame_offset_seconds: float = Field(
        DEFAULT_VIDEO_POSTER_FRAME_OFFSET_SECONDS,
        description="Timestamp (seconds) for extracting video poster frame.",
        ge=0,
    )
    poster_media_prefix: str = Field(
        DEFAULT_POSTER_MEDIA_PREFIX,
        description="Storage prefix for poster media objects.",
    )
    ffmpeg_path: str = Field(
        DEFAULT_FFMPEG_PATH,
        description="FFmpeg binary path.",
    )
    ffprobe_path: str = Field(
        DEFAULT_FFPROBE_PATH,
        description="FFprobe binary path.",
    )

    @property
    def domains(self) -> SettingsDomains:
        """Domain-scoped facade over the monolithic settings fields."""
        return SettingsDomains(
            runtime=RuntimeSettingsDomain(
                app_name=self.app_name,
                environment=self.environment,
                cloud_run_service=self.cloud_run_service,
                local_mode=self.local_mode,
                debug=self.debug,
                visual_test_mode=self.visual_test_mode,
                allow_local_urls=self.allow_local_urls,
                sentry_release=self.sentry_release,
                host_override=self.host_override,
                port_override=self.port_override,
            ),
            urls=ServiceUrlsDomain(
                site_url=self.site_url,
                ingestion_api_url=self.ingestion_api_url,
                ingestion_path_prefix=self.ingestion_path_prefix,
                frontend_dist_dir=self.frontend_dist_dir,
                admin_analytics_dist_dir=self.admin_analytics_dist_dir,
            ),
            consent_cookie=ConsentCookieDomain(
                consent_cookie_name=self.consent_cookie_name,
                consent_cookie_max_age_seconds=self.consent_cookie_max_age_seconds,
                consent_cookie_samesite=self.consent_cookie_samesite,
                consent_cookie_secure=self.consent_cookie_secure,
                consent_cookie_domain=self.consent_cookie_domain,
                consent_cookie_path=self.consent_cookie_path,
            ),
            analytics=AnalyticsDomain(
                analytics_raw_retention_days=self.analytics_raw_retention_days,
                analytics_dashboard_min_days=self.analytics_dashboard_min_days,
                analytics_dashboard_max_days=self.analytics_dashboard_max_days,
                analytics_churn_window_max_days=self.analytics_churn_window_max_days,
                analytics_rollup_days_back=self.analytics_rollup_days_back,
                analytics_sync_stale_minutes=self.analytics_sync_stale_minutes,
                analytics_top_queries_limit=self.analytics_top_queries_limit,
                analytics_top_posters_limit=self.analytics_top_posters_limit,
                analytics_rollup_retention_days=self.analytics_rollup_retention_days,
                analytics_user_day_retention_days=self.analytics_user_day_retention_days,
                analytics_time_zone=self.analytics_time_zone,
                analytics_admin_email_allowlist=self.analytics_admin_email_allowlist,
                sentry_api_base_url=self.sentry_api_base_url,
                sentry_org_slug=self.sentry_org_slug,
                sentry_project_slug=self.sentry_project_slug,
                sentry_api_token=self.sentry_api_token,
                analytics_sentry_top_issues_limit=self.analytics_sentry_top_issues_limit,
                gcp_billing_project_id=self.gcp_billing_project_id,
                gcp_billing_dataset=self.gcp_billing_dataset,
                gcp_billing_table=self.gcp_billing_table,
                gcp_billing_account_id=self.gcp_billing_account_id,
                gcp_billing_access_token=self.gcp_billing_access_token,
                ga4_api_base_url=self.ga4_api_base_url,
                ga4_property_id=self.ga4_property_id,
                ga4_access_token=self.ga4_access_token,
            ),
            external_apis=ExternalApiDomain(
                google_places_api_url=self.google_places_api_url,
                google_places_autocomplete_api_url=self.google_places_autocomplete_api_url,
                openrouter_api_url=self.openrouter_api_url,
                ecb_fx_rates_url=self.ecb_fx_rates_url,
                spotify_web_base_url=self.spotify_web_base_url,
                spotify_embed_base_url=self.spotify_embed_base_url,
                spotify_api_base_url=self.spotify_api_base_url,
                spotify_oauth_url=self.spotify_oauth_url,
                soundcloud_web_base_url=self.soundcloud_web_base_url,
                soundcloud_api_base_url=self.soundcloud_api_base_url,
                soundcloud_oauth_url=self.soundcloud_oauth_url,
                soundcloud_oembed_url=self.soundcloud_oembed_url,
                google_maps_base_url=self.google_maps_base_url,
                google_maps_search_base_url=self.google_maps_search_base_url,
                google_maps_api_base_url=self.google_maps_api_base_url,
                wikipedia_api_url=self.wikipedia_api_url,
            ),
            storage=StorageDomain(
                poster_storage_dir=self.poster_storage_dir,
                storage_dir=self.storage_dir,
                gcs_bucket_name=self.gcs_bucket_name,
                s3_bucket_name=self.s3_bucket_name,
            ),
            supabase=SupabaseDomain(
                supabase_url=self.supabase_url,
                supabase_browser_url=self.supabase_browser_url,
                supabase_database_url=self.supabase_database_url,
                supabase_publishable_key=self.supabase_publishable_key,
                supabase_secret_key=self.supabase_secret_key,
                supabase_management_api_url=self.supabase_management_api_url,
                supabase_management_project_ref=self.supabase_management_project_ref,
                supabase_management_api_key=self.supabase_management_api_key,
                supabase_storage_bucket=self.supabase_storage_bucket,
                supabase_storage_cache_control_seconds=self.supabase_storage_cache_control_seconds,
                supabase_plan=self.supabase_plan,
                supabase_database_limit_mb=self.supabase_database_limit_mb,
                supabase_storage_limit_gb=self.supabase_storage_limit_gb,
            ),
            pubsub=PubSubDomain(
                gcp_project_id_raw=self.gcp_project_id_raw,
                enrichment_topic=self.enrichment_topic,
                pubsub_emulator_host=self.pubsub_emulator_host,
                pubsub_service_account_email=self.pubsub_service_account_email,
                pubsub_audience=self.pubsub_audience,
                skip_pubsub_auth=self.skip_pubsub_auth,
                pubsub_timeout_seconds=self.pubsub_timeout_seconds,
                enrichment_poll_interval_seconds=self.enrichment_poll_interval_seconds,
                enrichment_timeout_seconds=self.enrichment_timeout_seconds,
            ),
            enrichment=EnrichmentDomain(
                openrouter_api_key=self.openrouter_api_key,
                openrouter_analytics_api_key=self.openrouter_analytics_api_key,
                openrouter_analytics_base_url=self.openrouter_analytics_base_url,
                openrouter_analytics_days=self.openrouter_analytics_days,
                text_model=self.text_model,
                scraper_model=self.scraper_model,
                matcher_model=self.matcher_model,
                multimodal_model=self.multimodal_model,
                compiler_max_tokens=self.compiler_max_tokens,
                scraper_max_tokens=self.scraper_max_tokens,
                vision_max_tokens=self.vision_max_tokens,
                openrouter_max_retries=self.openrouter_max_retries,
                openrouter_retry_backoff_base_seconds=self.openrouter_retry_backoff_base_seconds,
                openrouter_retry_backoff_max_seconds=self.openrouter_retry_backoff_max_seconds,
                google_places_api_key=self.google_places_api_key,
                spotify_client_id=self.spotify_client_id,
                spotify_client_secret=self.spotify_client_secret,
                soundcloud_client_id=self.soundcloud_client_id,
                soundcloud_client_secret=self.soundcloud_client_secret,
                spotify_timeout_seconds=self.spotify_timeout_seconds,
                soundcloud_timeout_seconds=self.soundcloud_timeout_seconds,
                website_metadata_timeout_seconds=self.website_metadata_timeout_seconds,
                wikipedia_timeout_seconds=self.wikipedia_timeout_seconds,
                batch_size=self.batch_size,
                polling_interval_seconds=self.polling_interval_seconds,
            ),
            dedupe=DedupeDomain(
                dedup_strong_match_threshold=self.dedup_strong_match_threshold,
                dedup_max_candidates=self.dedup_max_candidates,
                dedup_date_window_hours=self.dedup_date_window_hours,
            ),
            locale=LocaleDomain(
                default_timezone=self.default_timezone,
                default_region=self.default_region,
                default_currency=self.default_currency,
                fixed_cost_openai_codex_monthly_eur=self.fixed_cost_openai_codex_monthly_eur,
                fixed_cost_cursor_bugbot_monthly_usd=self.fixed_cost_cursor_bugbot_monthly_usd,
            ),
            auth=AuthDomain(
                auth_bypass=self.auth_bypass,
                auth_bypass_in_tests=self.auth_bypass_in_tests,
                auth_bypass_user_email=self.auth_bypass_user_email,
                auth_bypass_user_id=self.auth_bypass_user_id,
                auth_bypass_token=self.auth_bypass_token,
            ),
            media=MediaDomain(
                avatar_bucket_name=self.avatar_bucket_name,
                avatar_storage_prefix=self.avatar_storage_prefix,
                drafts_bucket_name=self.drafts_bucket_name,
                max_poster_media_files=self.max_poster_media_files,
                max_poster_video_files=self.max_poster_video_files,
                max_video_upload_bytes=self.max_video_upload_bytes,
                video_transcode_max_width=self.video_transcode_max_width,
                video_transcode_max_height=self.video_transcode_max_height,
                video_transcode_crf=self.video_transcode_crf,
                video_transcode_preset=self.video_transcode_preset,
                video_transcode_audio_bitrate=self.video_transcode_audio_bitrate,
                video_poster_frame_offset_seconds=self.video_poster_frame_offset_seconds,
                poster_media_prefix=self.poster_media_prefix,
                ffmpeg_path=self.ffmpeg_path,
                ffprobe_path=self.ffprobe_path,
            ),
        )

    @property
    def is_cloud_run(self) -> bool:
        """True when running inside Cloud Run."""
        return self.cloud_run_service is not None

    @property
    def is_test_env(self) -> bool:
        """True when running under pytest."""
        return "pytest" in sys.modules

    @computed_field
    @property
    def database_url(self) -> str | None:
        """Alias for supabase_database_url (backward-compatible)."""
        return self.supabase_database_url

    @property
    def gcp_project_id(self) -> str:
        """Resolve the GCP project ID, enforcing presence in Cloud Run."""
        if self.gcp_project_id_raw:
            return self.gcp_project_id_raw
        if self.is_cloud_run:
            raise RuntimeError("GCP project ID must be set in Cloud Run")
        return DEFAULT_GCP_PROJECT_ID

    def resolve_host(self, default: str) -> str:
        """Return HOST override when set, otherwise the provided default."""
        return self.host_override or default

    def resolve_port(self, default: int) -> int:
        """Return PORT override when set, otherwise the provided default."""
        return self.port_override if self.port_override is not None else default


def get_settings() -> Settings:
    """Load shared settings (new instance per call to reflect env changes)."""
    return Settings()


class SettingsProxy:
    """Proxy that resolves settings values on access."""

    def __init__(self) -> None:
        self._cached: Settings | None = None

    def _resolve(self) -> Settings:
        if "pytest" in sys.modules:
            return get_settings()
        if self._cached is None:
            self._cached = get_settings()
        return self._cached

    def refresh(self) -> None:
        """Clear the cached settings (useful for local reloads)."""
        self._cached = None

    def __getattr__(self, name: str) -> object:
        return getattr(self._resolve(), name)

    def __repr__(self) -> str:
        return repr(self._resolve())


settings = SettingsProxy()
