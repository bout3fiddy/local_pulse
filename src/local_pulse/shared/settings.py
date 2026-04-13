"""
Shared settings for all Local Pulse Python services.

Centralizes environment variables, defaults, and limits in one place so callers
can import a single settings object instead of scattered os.getenv() calls.
"""

import os
import sys

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from local_pulse.shared.secrets import get_secret
from local_pulse.shared.text_utils import strip_wrapping_quotes as _strip_wrapping_quotes_impl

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
DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL = "https://places.googleapis.com/v1/places:autocomplete"
DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL = "https://www.google.com/maps/search"

# Storage defaults.
DEFAULT_POSTER_STORAGE_DIR_LOCAL = "storage/posters"
DEFAULT_AVATAR_BUCKET_NAME = "user-avatars"
DEFAULT_AVATAR_STORAGE_PREFIX = "avatars"
DEFAULT_DRAFTS_BUCKET_NAME = "drafts"
DEFAULT_FRONTEND_DIST_DIR = "services/public-runtime/dist"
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

# Model defaults.
DEFAULT_MULTIMODAL_MODEL = "google/gemini-3.1-flash-lite-preview"

DEFAULT_INGESTION_PATH_PREFIX = "/ingestion"

# Other defaults.
DEFAULT_TIMEZONE = "UTC"
DEFAULT_CURRENCY = "USD"


def _default_poster_storage_dir() -> str:
    """Return the default poster storage directory."""
    return DEFAULT_POSTER_STORAGE_DIR_LOCAL


def _poster_storage_dir_default() -> str:
    """Resolve poster storage dir with STORAGE_DIR fallback."""
    return (
        os.getenv("POSTER_STORAGE_DIR") or os.getenv("STORAGE_DIR") or _default_poster_storage_dir()
    )


def _strip_wrapping_quotes(value: object) -> object:
    if not isinstance(value, str):
        return value
    result = _strip_wrapping_quotes_impl(value)
    return result or None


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

    # ---------------------------------------------------------------------
    # External API endpoints
    # ---------------------------------------------------------------------

    google_places_autocomplete_api_url: str = Field(
        DEFAULT_GOOGLE_PLACES_AUTOCOMPLETE_API_URL,
        description="Google Places autocomplete API endpoint.",
    )
    google_maps_search_base_url: str = Field(
        DEFAULT_GOOGLE_MAPS_SEARCH_BASE_URL,
        description="Google Maps search base URL used for place links.",
    )
    # ---------------------------------------------------------------------
    # Storage configuration
    # ---------------------------------------------------------------------

    poster_storage_dir: str = Field(
        default_factory=_poster_storage_dir_default,
        description="Local poster storage directory (absolute or relative path).",
    )

    # ---------------------------------------------------------------------
    # Cloudflare R2 configuration
    # ---------------------------------------------------------------------

    r2_account_id: str | None = Field(
        default_factory=lambda: get_secret("R2_ACCOUNT_ID"),
        description="Cloudflare account ID for R2 storage.",
    )
    r2_access_key_id: str | None = Field(
        default_factory=lambda: get_secret("R2_ACCESS_KEY_ID"),
        description="R2 S3-compatible access key ID.",
    )
    r2_secret_access_key: str | None = Field(
        default_factory=lambda: get_secret("R2_SECRET_ACCESS_KEY"),
        description="R2 S3-compatible secret access key.",
    )
    r2_bucket_name: str | None = Field(
        default_factory=lambda: get_secret("R2_BUCKET_NAME"),
        description="R2 bucket name for poster storage.",
    )
    r2_public_url: str | None = Field(
        default_factory=lambda: get_secret("R2_PUBLIC_URL"),
        description="R2 public URL prefix for serving stored objects (e.g. custom domain or r2.dev URL).",
    )
    poster_cdn_public_url: str | None = Field(
        default_factory=lambda: get_secret("POSTER_CDN_PUBLIC_URL"),
        validation_alias="POSTER_CDN_PUBLIC_URL",
        description="Optional CDN alias for published poster/media public URLs.",
    )

    @field_validator(
        "r2_account_id",
        "r2_access_key_id",
        "r2_secret_access_key",
        "r2_bucket_name",
        "r2_public_url",
        "poster_cdn_public_url",
        mode="before",
    )
    @classmethod
    def _normalize_r2_env_strings(cls, value: object) -> object:
        return _strip_wrapping_quotes(value)

    database_url: str | None = Field(
        default_factory=lambda: get_secret("DATABASE_URL"),
        validation_alias="DATABASE_URL",
        description="PostgreSQL connection string.",
    )
    # ---------------------------------------------------------------------
    # Model defaults
    # ---------------------------------------------------------------------

    multimodal_model: str | None = Field(
        default_factory=lambda: get_secret("MULTIMODAL_MODEL") or DEFAULT_MULTIMODAL_MODEL,
        description="Default multimodal model identifier (used as poster metadata).",
        validation_alias=AliasChoices("MULTIMODAL_MODEL", "VISION_MODEL"),
    )
    google_places_api_key: str | None = Field(
        default_factory=lambda: get_secret("GOOGLE_PLACES_API_KEY"),
        description="Google Places API key for venue enrichment.",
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
    upload_allowed_emails: str | None = Field(
        default_factory=lambda: get_secret("UPLOAD_ALLOWED_EMAILS"),
        description="Comma-separated allowlist of authenticated emails permitted to upload/enqueue.",
    )
    reviewer_allowed_emails: str | None = Field(
        default_factory=lambda: get_secret("REVIEWER_ALLOWED_EMAILS"),
        description="Comma-separated allowlist of emails permitted to use reviewer mode. '*' = all authenticated users.",
    )

    # ---------------------------------------------------------------------
    # Auth provider configuration
    # ---------------------------------------------------------------------

    auth_provider: str = Field(
        default="hanko",
        validation_alias="AUTH_PROVIDER",
        description="Auth provider identifier (e.g. 'hanko').",
    )
    hanko_api_url: str | None = Field(
        default=None,
        validation_alias="HANKO_API_URL",
        description="Hanko API URL (e.g. 'https://<uuid>.hanko.io').",
    )

    @field_validator("auth_provider", "hanko_api_url", mode="before")
    @classmethod
    def _normalize_auth_provider_strings(cls, value: object) -> object:
        return _strip_wrapping_quotes(value)

    # ---------------------------------------------------------------------
    # Observability provider configuration
    # ---------------------------------------------------------------------

    observability_provider: str = Field(
        default="sentry",
        validation_alias="OBSERVABILITY_PROVIDER",
        description="Observability provider identifier (e.g. 'sentry', 'noop').",
    )

    # ---------------------------------------------------------------------
    # Geocoding provider configuration
    # ---------------------------------------------------------------------

    geocoding_provider: str = Field(
        default="google_places",
        validation_alias="GEOCODING_PROVIDER",
        description="Geocoding provider identifier (e.g. 'google_places').",
    )

    # ---------------------------------------------------------------------
    # Media buckets
    # ---------------------------------------------------------------------

    avatar_bucket_name: str = Field(
        DEFAULT_AVATAR_BUCKET_NAME,
        description="Storage bucket name for user avatars.",
    )
    avatar_storage_prefix: str = Field(
        DEFAULT_AVATAR_STORAGE_PREFIX,
        description="Storage prefix for avatar objects.",
    )
    drafts_bucket_name: str = Field(
        DEFAULT_DRAFTS_BUCKET_NAME,
        description="Storage bucket name for draft posters.",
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
    def is_test_env(self) -> bool:
        """True when running under pytest."""
        return "pytest" in sys.modules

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
