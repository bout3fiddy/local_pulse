"""Cross-domain workflow status constants.

Poster and draft lifecycle states used by ingestion, MCP, and pipeline.
"""

# Poster statuses
POSTER_STATUS_PENDING = "pending"
POSTER_STATUS_ENRICHED = "enriched"
POSTER_STATUS_COMPILED = "compiled"
POSTER_STATUS_REJECTED = "rejected"
POSTER_STATUS_FAILED = "failed"

# Draft statuses
DRAFT_STATUS_READY = "ready"
DRAFT_STATUS_PROCESSING = "processing"
DRAFT_STATUS_FAILED = "failed"

# Composite status sets
DRAFT_READY_POSTER_STATUSES = (POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED)

# Signed URL TTLs
DRAFT_SIGNED_URL_TTL_SECONDS = 900
AVATAR_SIGNED_URL_TTL_SECONDS = 3600

# Draft pagination
DRAFTS_PAGE_LIMIT = 50
