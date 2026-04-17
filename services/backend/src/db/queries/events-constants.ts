/**
 * Frontend repository constants. Port of
 * `src/local_pulse/public_runtime/constants.py`.
 *
 * These knobs are baked into the RRF SQL at build time — change them in
 * lockstep with the Python constants or the hybrid-search scoring will
 * drift.
 */

export const CONFIDENCE_THRESHOLD = 0.7;
export const POSTER_LOOKUP_LIMIT = 1;
export const MAX_ENTITIES_PER_EVENT = 200;
export const MAX_USER_LIKES = 200;
export const MAX_LIKE_STATUS_BATCH = 50;
export const MAX_FILTER_POSTERS = 2000;

/** pg tsvector config used by the search CTE. */
export const TEXT_SEARCH_CONFIG = "simple";
/** pg_trgm threshold scoped per-transaction; default is 0.3. */
export const TRGM_SIMILARITY_LIMIT = 0.28;
/** Minimum cosine similarity for the ANN vector CTE. */
export const VEC_SIMILARITY_THRESHOLD = 0.25;
/** RRF k constant — the fusion denominator offset. */
export const RRF_K = 60;
export const EVENT_SLUG_LOOKUP_LIMIT = 50;

// Cache-control constants
export const EVENTS_CACHE_MAX_AGE_SECONDS = 60;
export const EVENTS_CACHE_SWR_SECONDS = 300;
export const SEARCH_CACHE_CONTROL = "no-store";
export const PRIVATE_EVENT_DETAIL_CACHE_CONTROL = "private, no-store";

// Search limits
export const SEARCH_QUERY_MIN_LENGTH = 2;
export const SEARCH_QUERY_MAX_LENGTH = 200;
export const SEARCH_LIMIT_DEFAULT = 30;
export const SEARCH_LIMIT_MAX = 50;
