/**
 * Small constants ported from `public_runtime/constants.py` and
 * `public_runtime/api/route_constants.py`. Keep this file free of runtime
 * dependencies so handlers can import it cheaply.
 */

// ---------------------------------------------------------------------------
// Database/query limits (public_runtime/constants.py)
// ---------------------------------------------------------------------------

export const CONFIDENCE_THRESHOLD = 0.7;
export const POSTER_LOOKUP_LIMIT = 1;
export const MAX_ENTITIES_PER_EVENT = 200;
export const MAX_USER_LIKES = 200;
export const MAX_LIKE_STATUS_BATCH = 50;
export const MAX_FILTER_POSTERS = 2000;
export const TEXT_SEARCH_CONFIG = "simple";
export const TRGM_SIMILARITY_LIMIT = 0.28;
export const VEC_SIMILARITY_THRESHOLD = 0.25;
export const RRF_K = 60;
export const EVENT_SLUG_LOOKUP_LIMIT = 50;

export const POSTER_DELETE_QUERIES: readonly string[] = [
  "DELETE FROM event_likes WHERE poster_id = $1",
  "DELETE FROM poster_media WHERE poster_id = $1",
  "DELETE FROM events WHERE poster_id = $1",
];

// ---------------------------------------------------------------------------
// Route cache headers (public_runtime/api/route_constants.py)
// ---------------------------------------------------------------------------

export function buildCacheControl(maxAgeSeconds: number, swrSeconds: number): string {
  return `public, max-age=${maxAgeSeconds}, stale-while-revalidate=${swrSeconds}`;
}

export const EVENTS_CACHE_MAX_AGE_SECONDS = 60;
export const EVENTS_CACHE_SWR_SECONDS = 300;
export const SEARCH_CACHE_CONTROL = "no-store";

export const SEARCH_QUERY_MIN_LENGTH = 2;
export const SEARCH_QUERY_MAX_LENGTH = 200;
export const SEARCH_LIMIT_DEFAULT = 30;
export const SEARCH_LIMIT_MAX = 50;

export const PERF_LOG_ALWAYS_MS = 0.0;
export const PERF_LOG_SLOW_MS = 200.0;

export const STATIC_CACHE_MAX_AGE_SECONDS = 31_536_000;
export const STATIC_CACHE_CONTROL = `public, max-age=${STATIC_CACHE_MAX_AGE_SECONDS}, immutable`;
export const STATIC_PATH_PREFIXES = ["/static/", "/assets/"] as const;
export const HTML_CACHE_CONTROL = "no-store";
export const SERVICE_WORKER_CACHE_CONTROL = "no-cache";

export const SEO_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600";

export const AVATAR_FILE_EXTENSION = ".jpg";
export const AVATAR_PATH_MAX_LENGTH = 256;
export const ONBOARDING_CITIES_MAX = 4;
