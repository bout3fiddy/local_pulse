/**
 * Shared backend constants. Keep this file free of runtime dependencies
 * so handlers can import it cheaply.
 */

// ---------------------------------------------------------------------------
// Database/query limits
// ---------------------------------------------------------------------------

const CONFIDENCE_THRESHOLD = 0.7;
const POSTER_LOOKUP_LIMIT = 1;
const MAX_ENTITIES_PER_EVENT = 200;
const MAX_USER_LIKES = 200;
const MAX_LIKE_STATUS_BATCH = 50;
const MAX_FILTER_POSTERS = 2000;
const TEXT_SEARCH_CONFIG = "simple";
const TRGM_SIMILARITY_LIMIT = 0.28;
const VEC_SIMILARITY_THRESHOLD = 0.25;
const RRF_K = 60;
const EVENT_SLUG_LOOKUP_LIMIT = 50;

const POSTER_DELETE_QUERIES: readonly string[] = [
  "DELETE FROM event_likes WHERE poster_id = $1",
  "DELETE FROM poster_media WHERE poster_id = $1",
  "DELETE FROM events WHERE poster_id = $1",
];

// ---------------------------------------------------------------------------
// Route cache headers
// ---------------------------------------------------------------------------

function buildCacheControl(maxAgeSeconds: number, swrSeconds: number): string {
  return `public, max-age=${maxAgeSeconds}, stale-while-revalidate=${swrSeconds}`;
}

const EVENTS_CACHE_MAX_AGE_SECONDS = 60;
const EVENTS_CACHE_SWR_SECONDS = 300;
const SEARCH_CACHE_CONTROL = "no-store";

const SEARCH_QUERY_MIN_LENGTH = 2;
const SEARCH_QUERY_MAX_LENGTH = 200;
const SEARCH_LIMIT_DEFAULT = 30;
const SEARCH_LIMIT_MAX = 50;

const STATIC_CACHE_MAX_AGE_SECONDS = 31_536_000;
export const STATIC_CACHE_CONTROL = `public, max-age=${STATIC_CACHE_MAX_AGE_SECONDS}, immutable`;
const STATIC_PATH_PREFIXES = ["/static/", "/assets/"] as const;
export const HTML_CACHE_CONTROL = "no-store";
export const SERVICE_WORKER_CACHE_CONTROL = "no-cache";

export const SEO_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";

const AVATAR_FILE_EXTENSION = ".jpg";
const AVATAR_PATH_MAX_LENGTH = 256;
const ONBOARDING_CITIES_MAX = 4;
