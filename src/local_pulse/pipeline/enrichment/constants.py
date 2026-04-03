"""Pipeline enrichment tuning constants.

Owns SoundCloud, Google Places pricing, website scraper,
entity enrichment, and overlap/naming constants used by the
enrichment pipeline.  Imported by pipeline modules only — do not
import into ingestion or MCP.
"""

# ---------------------------------------------------------------------------
# Spotify thresholds & configuration
# ---------------------------------------------------------------------------

SPOTIFY_MIN_FOLLOWERS = 10
SPOTIFY_MIN_POPULARITY = 5
SPOTIFY_OBSCURE_FOLLOWERS = 100
SPOTIFY_OBSCURE_POPULARITY = 10
SPOTIFY_MAX_SEARCH_LIMIT = 50
SPOTIFY_MIN_MATCH_SCORE = 0.7

# Spotify ID validation
SPOTIFY_ID_MIN_LENGTH = 20
SPOTIFY_ID_MAX_LENGTH = 24

# Spotify API configuration
SPOTIFY_DEFAULT_SEARCH_LIMIT = 20
SPOTIFY_DEFAULT_MARKET = "US"
SPOTIFY_API_TIMEOUT_SECONDS = 30
SPOTIFY_MAX_RETRIES = 3
SPOTIFY_CANDIDATE_DETAILS_CONCURRENCY_LIMIT = 3

# ---------------------------------------------------------------------------
# SoundCloud configuration
# ---------------------------------------------------------------------------

SOUNDCLOUD_DEFAULT_SEARCH_LIMIT = 20
SOUNDCLOUD_MAX_SEARCH_LIMIT = 200
SOUNDCLOUD_API_TIMEOUT_SECONDS = 15
SOUNDCLOUD_OEMBED_DEFAULT_TRACK_HEIGHT = 166
SOUNDCLOUD_OEMBED_DEFAULT_PLAYLIST_HEIGHT = 450
SOUNDCLOUD_MIN_FOLLOWERS = 1
SOUNDCLOUD_MIN_TRACKS = 1
SOUNDCLOUD_CANDIDATE_DETAILS_CONCURRENCY_LIMIT = 3
SOUNDCLOUD_MIN_MATCH_SCORE = 0.7

# SoundCloud match scoring — name is the primary signal, engagement is a tiebreaker
SOUNDCLOUD_SCORE_WEIGHT_NAME = 0.85
SOUNDCLOUD_SCORE_WEIGHT_ENGAGEMENT = 0.15
SOUNDCLOUD_FOLLOWERS_SCALE = 10_000
SOUNDCLOUD_TRACKS_SCALE = 50
SOUNDCLOUD_PLAYLISTS_SCALE = 10
SOUNDCLOUD_FAVORITES_SCALE = 1_000
SOUNDCLOUD_REPOSTS_SCALE = 100

# ---------------------------------------------------------------------------
# Google Places API pricing tiers
# ---------------------------------------------------------------------------

GOOGLE_PLACES_TIER_100K = 100_000
GOOGLE_PLACES_TIER_500K = 500_000
GOOGLE_PLACES_TIER_1M = 1_000_000
GOOGLE_PLACES_TIER_5M = 5_000_000

# ---------------------------------------------------------------------------
# Website scraper configuration
# ---------------------------------------------------------------------------

WEBSITE_SCRAPER_TIMEOUT_SECONDS = 10
WEBSITE_SCRAPER_MAX_REDIRECTS = 3
WEBSITE_SCRAPER_CONCURRENCY_LIMIT = 5
WEBSITE_SCRAPER_MAX_PARAGRAPH_COUNT = 8
WEBSITE_SCRAPER_MAX_PARAGRAPH_CHARS = 320
WEBSITE_SCRAPER_MAX_STRUCTURED_CHARS = 4000
WEBSITE_SCRAPER_MAX_SNIPPETS_PER_SECTION = 6
WEBSITE_SCRAPER_MIN_PARAGRAPH_LENGTH = 40
WEBSITE_SCRAPER_MIN_FACTS_FOR_SUMMARY = 3
WEBSITE_SCRAPER_MAX_FACTS_FOR_SUMMARY = 10

# ---------------------------------------------------------------------------
# Entity enrichment
# ---------------------------------------------------------------------------

ENTITY_CACHE_TTL_DAYS = 30
DEFAULT_VENUE_CONFIDENCE = 0.95
DEFAULT_ENTITY_CONFIDENCE = 0.9
DEFAULT_ENRICHED_ENTITY_LIMIT = 5
MAX_ENRICHED_ENTITY_LIMIT = 10
ENRICHMENT_VERSION = "v3_deep_enrichment"
ENTITY_ENRICHMENT_CONCURRENCY_LIMIT = 3
# ---------------------------------------------------------------------------
# Overlap / naming thresholds (entity matching)
# ---------------------------------------------------------------------------

NAME_OVERLAP_THRESHOLD = 0.8
MIN_NAME_LENGTH_FOR_SUBSTRING = 3

# ---------------------------------------------------------------------------
# Misc pipeline parsing
# ---------------------------------------------------------------------------

CODE_BLOCK_MIN_LINES = 2
