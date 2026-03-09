"""Route-level constants and cache helpers for frontend API endpoints."""

# Cache controls
EVENTS_CACHE_MAX_AGE_SECONDS = 60
EVENTS_CACHE_SWR_SECONDS = 300
SEARCH_CACHE_CONTROL = "no-store"

# Search limits
SEARCH_QUERY_MIN_LENGTH = 2
SEARCH_QUERY_MAX_LENGTH = 200
SEARCH_LIMIT_DEFAULT = 30
SEARCH_LIMIT_MAX = 50

# Telemetry
TELEMETRY_ERROR_MAX_LENGTH = 500
TELEMETRY_FIELD_MAX_LENGTH = 120
TELEMETRY_ROUTE_MAX_LENGTH = 200
TELEMETRY_REGION_HEADERS = (
    "X-Geo-Country",
    "CF-IPCountry",
    "X-Appengine-Country",
    "X-Region",
)

# Consent
CONSENT_VERSION = 2

# Performance instrumentation
PERF_LOG_ALWAYS_MS = 0.0
PERF_LOG_SLOW_MS = 200.0

# Static assets
STATIC_CACHE_MAX_AGE_SECONDS = 31_536_000
STATIC_CACHE_CONTROL = f"public, max-age={STATIC_CACHE_MAX_AGE_SECONDS}, immutable"
STATIC_PATH_PREFIXES = ("/static/", "/assets/")
HTML_CACHE_CONTROL = "no-store"
SERVICE_WORKER_CACHE_CONTROL = "no-cache"

# SEO
SEO_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600"

# Profile and onboarding
AVATAR_FILE_EXTENSION = ".jpg"
AVATAR_PATH_MAX_LENGTH = 256
ONBOARDING_CITIES = ("Amsterdam", "Rotterdam", "Utrecht", "The Hague")
ONBOARDING_CITIES_MAX = len(ONBOARDING_CITIES)


def build_cache_control(max_age_seconds: int, swr_seconds: int) -> str:
    """
    Build Cache-Control header value for public endpoints.

    @type max_age_seconds: int
    @param max_age_seconds: Browser cache max-age in seconds

    @type swr_seconds: int
    @param swr_seconds: Stale-while-revalidate window in seconds

    @rtype: str
    @return: Cache-Control header value
    """
    return f"public, max-age={max_age_seconds}, stale-while-revalidate={swr_seconds}"
