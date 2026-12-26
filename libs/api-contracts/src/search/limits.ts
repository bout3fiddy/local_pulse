/**
 * List / batch limits and cache-control constants shared across
 * REST, CLI, and MCP. Single source of truth — each surface imports from
 * here so they cannot drift.
 */

/** Max `?limit=` accepted by `GET /api/events` and `GET /api/events/past`. */
export const LIST_LIMIT_MAX = 1000;

/** Default `?limit=` when omitted on `GET /api/events`. */
export const LIST_LIMIT_DEFAULT = 50;

/** Upper bound on `poster_ids` in `POST /api/events/batch`. */
export const BATCH_MAX_POSTER_IDS = 100;

// ----- HTTP cache headers ---------------------------------------------------

export const EVENTS_CACHE_MAX_AGE_SECONDS = 60;
export const EVENTS_CACHE_SWR_SECONDS = 300;
