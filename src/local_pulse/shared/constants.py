"""Shared constants — truly cross-domain primitives only.

Domain-specific constants live in their owning modules:
  - Pipeline enrichment tuning: local_pulse.pipeline.enrichment.constants
  - Workflow statuses: local_pulse.shared.status_constants
  - Entity field limits: local_pulse.shared.entity_limits
  - Entity type labels: local_pulse.shared.entity_types
  - Venue/Places config: local_pulse.shared.venue_constants
"""

# NOTE: Runtime configuration values must be read from settings at call time.
# Do not add settings-derived values here.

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
DISPLAY_NAME_MIN_LENGTH = 1
DISPLAY_NAME_MAX_LENGTH = 40

# File Size
BYTES_IN_KB = 1024

# Time Validation
MAX_HOURS = 23
MAX_MINUTES = 59
TIME_PARTS_COUNT = 2

MIN_WORD_LENGTH = 3

# Minimum lengths for various validations
MIN_HANDLE_DOMAIN_LENGTH = 5

MIN_PATH_PART_LENGTH = 3
MIN_LIST_DISPLAY_LIMIT = 5

# Locale
MONTHFIRST_REGIONS = ("US", "CA", "MX")
