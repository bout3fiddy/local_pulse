"""Shared constants for the application."""

from apps.shared.settings import settings

# Site Configuration
SITE_URL = settings.site_url
INGESTION_API_URL = settings.ingestion_api_url
# DEFAULT_REGION is intentionally optional - prefer inferring from location data
# Set via DEFAULT_REGION env var if you need a fallback for your deployment
DEFAULT_REGION: str | None = settings.default_region
UNKNOWN_REGION = "unknown"
DEFAULT_GCP_TOPIC = settings.enrichment_topic
DEFAULT_EMBEDDING_MODEL = settings.default_embedding_model

# Timezone Configuration
# Default timezone for date/time operations. UTC is the neutral international default.
# Set via DEFAULT_TIMEZONE env var if you need a specific timezone for your deployment.
DEFAULT_TZ = settings.default_timezone

# External Service Base URLs
SPOTIFY_WEB_BASE = settings.spotify_web_base_url
SPOTIFY_EMBED_BASE = settings.spotify_embed_base_url
GOOGLE_MAPS_BASE = settings.google_maps_base_url
GOOGLE_MAPS_API_BASE = settings.google_maps_api_base_url
GOOGLE_MAPS_SEARCH_BASE = settings.google_maps_search_base_url

# HTTP Status Codes
HTTP_OK = 200
HTTP_NOT_FOUND = 404

# String Length Limits
MIN_DESCRIPTION_LENGTH = 10
MIN_MEANINGFUL_DESCRIPTION_LENGTH = 20

MIN_SUBSTANTIAL_CONTENT_LENGTH = 100
CONTENT_PREVIEW_LENGTH_100 = 100
CONTENT_PREVIEW_LENGTH_200 = 200
MIN_CITY_NAME_LENGTH = 2
MAX_CITY_NAME_LENGTH = 50
MAX_URL_LENGTH = 2000
MAX_LOCATION_HINT_LENGTH = 255
MAX_EXTRA_CONTEXT_LENGTH = 5000
MAX_EVENT_TITLE_LENGTH = 200
MAX_EVENT_DESCRIPTION_LENGTH = MAX_EXTRA_CONTEXT_LENGTH
MAX_EVENT_TYPE_LENGTH = 100
MAX_TAG_LENGTH = 50
MAX_VENUE_NAME_LENGTH = 200
MAX_VENUE_ADDRESS_LENGTH = MAX_LOCATION_HINT_LENGTH
MAX_PLACE_ID_LENGTH = 255
MAX_PERFORMER_NAME_LENGTH = 200
MAX_PULSE_SCRIPT_LENGTH = 100_000


# Spotify Thresholds
SPOTIFY_MIN_FOLLOWERS = 10
SPOTIFY_MIN_POPULARITY = 5
SPOTIFY_OBSCURE_FOLLOWERS = 100
SPOTIFY_OBSCURE_POPULARITY = 10
SPOTIFY_MAX_RELATED_ARTISTS = 5
SPOTIFY_MAX_SEARCH_LIMIT = 50

# Spotify ID Validation
# Spotify artist IDs are 22-character base62 strings (alphanumeric only)
# Allow slight flexibility (20-24 chars) to handle edge cases
SPOTIFY_ID_MIN_LENGTH = 20
SPOTIFY_ID_MAX_LENGTH = 24

# Slug/ID Parsing
HEX_ID_LENGTH = 8
SLUG_MIN_PARTS_WITH_COUNTER = 3
SLUG_MIN_PARTS = 2

# Display Truncation
DISPLAY_NAME_TRUNCATE_40 = 40
DISPLAY_NAME_TRUNCATE_35 = 35
DISPLAY_NAME_TRUNCATE_25 = 25
DISPLAY_NAME_MIN_LENGTH = 1
DISPLAY_NAME_MAX_LENGTH = 40


# File Size
BYTES_IN_KB = 1024

# Time Validation
MAX_HOURS = 23
MAX_MINUTES = 59
TIME_PARTS_COUNT = 2

# Postal Code Parsing
MAX_POSTAL_CODE_LENGTH = 6

MIN_WORD_LENGTH = 3

# CLI Argument Parsing
MIN_ARGS_WITH_OPTION = 2
MIN_ARGS_WITH_VALUE = 3

# API Pricing Tiers
GOOGLE_PLACES_TIER_100K = 100_000
GOOGLE_PLACES_TIER_500K = 500_000
GOOGLE_PLACES_TIER_1M = 1_000_000
GOOGLE_PLACES_TIER_5M = 5_000_000
EXA_NEURAL_RESULTS_THRESHOLD = 25

# Safety Limits
MAX_SLUG_SUFFIX_ATTEMPTS = 1000
MAX_POSTERS_PER_USER = 5

# Overlap Thresholds
NAME_OVERLAP_THRESHOLD = 0.8
MIN_NAME_LENGTH_FOR_SUBSTRING = 3

# Markdown Code Block Lines
CODE_BLOCK_MIN_LINES = 2

# Minimum lengths for various validations
MIN_HANDLE_DOMAIN_LENGTH = 5
MIN_TEXT_LENGTH_FOR_DATE = 5

MIN_PATH_PART_LENGTH = 3
MIN_LIST_DISPLAY_LIMIT = 5

# Tuple/List length checks
TUPLE_MIN_LENGTH = 2
BEARER_TOKEN_PARTS = 2

# Entity Cache Configuration
ENTITY_CACHE_TTL_DAYS = 30
DRAFT_SIGNED_URL_TTL_SECONDS = 900
AVATAR_SIGNED_URL_TTL_SECONDS = 3600
AVATAR_BUCKET_NAME = settings.avatar_bucket_name
AVATAR_STORAGE_PREFIX = settings.avatar_storage_prefix
DRAFTS_BUCKET_NAME = settings.drafts_bucket_name
DRAFTS_PAGE_LIMIT = 50
DEFAULT_VENUE_CONFIDENCE = 0.95
DEFAULT_ENTITY_CONFIDENCE = 0.9
DEFAULT_ENRICHED_ENTITY_LIMIT = 5
MAX_ENRICHED_ENTITY_LIMIT = 10
ENRICHMENT_VERSION = "v3_deep_enrichment"
MONTHFIRST_REGIONS = ("US", "CA", "MX")
VENUE_ENTITY_TYPES = ("Venue", "venue", "VENUE")
PERFORMER_ENTITY_TYPES = ("Performer", "Musician", "DJ", "Band")

# Spotify API Configuration
SPOTIFY_DEFAULT_SEARCH_LIMIT = 20  # Maximum results per search
SPOTIFY_DEFAULT_MARKET = "US"  # Default market for searches
SPOTIFY_API_TIMEOUT_SECONDS = 30  # Request timeout in seconds
SPOTIFY_MAX_RETRIES = 3  # Maximum number of retry attempts
SPOTIFY_RECOMMENDATIONS_LIMIT = 20  # Recommendations API result limit
SPOTIFY_CLI_SEARCH_LIMIT = 10  # CLI --search command result limit
SPOTIFY_CLI_QUICK_SEARCH_LIMIT = 5  # CLI default artist search limit

# Google Places API Configuration
GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS = 15.0  # Request timeout in seconds
GOOGLE_PLACES_DEFAULT_MAX_RESULTS = 20  # Maximum results per search
GOOGLE_PLACES_API_MAX_RESULTS = 20  # Maximum allowed by Google Places API
VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH = 3  # Minimum chars before querying providers
VENUE_AUTOCOMPLETE_MAX_RESULTS = 6  # Max suggestions returned for autocomplete

# Website scraper configuration
WEBSITE_SCRAPER_TIMEOUT_SECONDS = 10  # Request timeout in seconds
WEBSITE_SCRAPER_MAX_REDIRECTS = 3
WEBSITE_SCRAPER_CONCURRENCY_LIMIT = 5
WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT = 8
WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS = 320
WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS = 4000
WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION = 6
WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH = 40
WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY = 3
WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY = 10
