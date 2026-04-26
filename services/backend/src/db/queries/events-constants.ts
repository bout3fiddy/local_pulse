/**
 * Event repository constants baked into the RRF SQL at build time.
 * Keep in sync with `constants.ts` so hybrid-search scoring stays
 * consistent.
 *
 * Cross-surface search/limits/cache constants live in
 * `@localpulse/api-contracts` (`search/limits.ts`) as of WP-06; they are
 * re-exported here so local callers keep their existing import paths but
 * cannot drift from the contract.
 */

import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_MAX,
  PRIVATE_EVENT_DETAIL_CACHE_CONTROL,
  SEARCH_CACHE_CONTROL,
  SEARCH_LIMIT_DEFAULT,
  SEARCH_LIMIT_MAX,
  SEARCH_QUERY_MAX_LENGTH,
  SEARCH_QUERY_MIN_LENGTH,
} from "@localpulse/api-contracts";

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

// ----- Re-exports of cross-surface constants (see @localpulse/api-contracts) ----
export {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_MAX,
  SEARCH_CACHE_CONTROL,
  PRIVATE_EVENT_DETAIL_CACHE_CONTROL,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_QUERY_MAX_LENGTH,
  SEARCH_LIMIT_DEFAULT,
  SEARCH_LIMIT_MAX,
};
