"""Frontend constants for database queries and limits."""

CONFIDENCE_THRESHOLD = 0.70
POSTER_LOOKUP_LIMIT = 1
MAX_ENTITIES_PER_EVENT = 200
MAX_USER_LIKES = 200
MAX_LIKE_STATUS_BATCH = 50
MAX_FILTER_POSTERS = 2000
TEXT_SEARCH_CONFIG = "english"
EVENT_LIST_BATCH_SIZE = 200
EVENT_LIST_MAX_SCAN_BATCHES = 10
EVENT_SLUG_LOOKUP_LIMIT = 50

POSTER_DELETE_QUERIES = (
    "DELETE FROM event_likes WHERE poster_id = $1",
    "DELETE FROM poster_media WHERE poster_id = $1",
    "DELETE FROM events WHERE poster_id = $1",
    "DELETE FROM vision_analysis WHERE poster_id = $1",
)
