"""Shared constants — truly cross-domain primitives only.

Domain-specific constants have been moved to their owning modules:
  - Pipeline enrichment tuning: local_pulse.pipeline.enrichment.constants
  - Workflow statuses: local_pulse.shared.status_constants
  - Entity field limits: local_pulse.shared.entity_limits
  - Venue/Places config: local_pulse.shared.venue_constants
"""

# ---------------------------------------------------------------------------
# Re-exports for backward compatibility (importers being migrated)
# ---------------------------------------------------------------------------

# Pipeline enrichment re-exports (importers being migrated)
from local_pulse.pipeline.enrichment.constants import (  # noqa: F401
    DEFAULT_ENTITY_CONFIDENCE,
    ENRICHMENT_VERSION,
    SOUNDCLOUD_MIN_FOLLOWERS,
    SOUNDCLOUD_MIN_TRACKS,
    SPOTIFY_API_TIMEOUT_SECONDS,
    SPOTIFY_DEFAULT_MARKET,
    SPOTIFY_DEFAULT_SEARCH_LIMIT,
    SPOTIFY_MAX_RETRIES,
    SPOTIFY_MAX_SEARCH_LIMIT,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
    SPOTIFY_OBSCURE_FOLLOWERS,
    SPOTIFY_OBSCURE_POPULARITY,
    WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS,
)
from local_pulse.shared.entity_limits import (  # noqa: F401
    CONTENT_PREVIEW_LENGTH_100,
    CONTENT_PREVIEW_LENGTH_200,
    MAX_CITY_NAME_LENGTH,
    MAX_EVENT_DESCRIPTION_LENGTH,
    MAX_EVENT_TITLE_LENGTH,
    MAX_EVENT_TYPE_LENGTH,
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_PERFORMER_NAME_LENGTH,
    MAX_PLACE_ID_LENGTH,
    MAX_PULSE_SCRIPT_LENGTH,
    MAX_TAG_LENGTH,
    MAX_URL_LENGTH,
    MAX_VENUE_ADDRESS_LENGTH,
    MAX_VENUE_NAME_LENGTH,
    MIN_CITY_NAME_LENGTH,
    MIN_DESCRIPTION_LENGTH,
    MIN_MEANINGFUL_DESCRIPTION_LENGTH,
    MIN_SUBSTANTIAL_CONTENT_LENGTH,
)
from local_pulse.shared.entity_types import (  # noqa: F401
    PERFORMER_ENTITY_TYPE_LABELS,
    VENUE_ENTITY_TYPE_LABELS,
)
from local_pulse.shared.status_constants import (  # noqa: F401
    AVATAR_SIGNED_URL_TTL_SECONDS,
    DRAFT_READY_POSTER_STATUSES,
    DRAFT_SIGNED_URL_TTL_SECONDS,
    DRAFT_STATUS_FAILED,
    DRAFT_STATUS_PROCESSING,
    DRAFT_STATUS_READY,
    DRAFTS_PAGE_LIMIT,
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_FAILED,
    POSTER_STATUS_REJECTED,
)
from local_pulse.shared.venue_constants import (  # noqa: F401
    GOOGLE_PLACES_API_MAX_RESULTS,
    GOOGLE_PLACES_DEFAULT_MAX_RESULTS,
    GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS,
    VENUE_AUTOCOMPLETE_MAX_RESULTS,
    VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH,
)

# NOTE: Runtime configuration values must be read from settings at call time.
# Do not add settings-derived values here.

# ---------------------------------------------------------------------------
# Truly cross-domain constants
# ---------------------------------------------------------------------------

# Site/Region
UNKNOWN_REGION = "unknown"

# HTTP Status Codes
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
HTTP_NOT_FOUND = 404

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

# Safety Limits
MAX_SLUG_SUFFIX_ATTEMPTS = 1000

# Minimum lengths for various validations
MIN_HANDLE_DOMAIN_LENGTH = 5
MIN_TEXT_LENGTH_FOR_DATE = 5

MIN_PATH_PART_LENGTH = 3
MIN_LIST_DISPLAY_LIMIT = 5

# Tuple/List length checks
TUPLE_MIN_LENGTH = 2
BEARER_TOKEN_PARTS = 2

# Locale
MONTHFIRST_REGIONS = ("US", "CA", "MX")

# Entity type aliases (re-exported from entity_types)
VENUE_ENTITY_TYPES = VENUE_ENTITY_TYPE_LABELS
PERFORMER_ENTITY_TYPES = PERFORMER_ENTITY_TYPE_LABELS
