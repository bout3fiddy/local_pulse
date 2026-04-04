"""Cross-domain enrichment and parsing primitives.

Small constants shared by ingestion, pipeline, and public-runtime that
don't belong to a narrower domain module.
"""

# Site/Region
UNKNOWN_REGION = "unknown"
MONTHFIRST_REGIONS = ("US", "CA", "MX")

# Slug/ID Parsing
HEX_ID_LENGTH = 8
SLUG_MIN_PARTS_WITH_COUNTER = 3
SLUG_MIN_PARTS = 2

# File Size
BYTES_IN_KB = 1024

# Minimum lengths for various validations
MIN_WORD_LENGTH = 3
MIN_HANDLE_DOMAIN_LENGTH = 5
MIN_PATH_PART_LENGTH = 3
MIN_LIST_DISPLAY_LIMIT = 5
