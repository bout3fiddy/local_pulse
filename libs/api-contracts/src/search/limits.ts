/**
 * Search / list / batch limits and cache-control constants shared across
 * REST, CLI, and MCP. Single source of truth — each surface imports from
 * here so they cannot drift.
 *
 * Scope choices (see DECISIONS.md):
 *
 *   SEARCH_LIMIT_MAX        = 100   (contract-wide cap)
 *   SEARCH_LIMIT_DEFAULT    = 30    (backend-chosen default per request)
 *   SEARCH_QUERY_MIN_LENGTH = 2     (short-circuits embedding work)
 *   SEARCH_QUERY_MAX_LENGTH = 200
 *   BATCH_MAX_POSTER_IDS    = 100   (contract-wide; batch detail fetch)
 *
 * MCP uses its own narrower `SEARCH_LIMIT` (in `mcp/tools.ts`) because the
 * MCP wire contract is pinned independently — see DECISIONS.md.
 */

/** Max results a single `POST /api/events/search` call returns. */
export const SEARCH_LIMIT_MAX = 100;

/**
 * Max `?limit=` accepted by `GET /api/events` and `GET /api/events/past`.
 * The list endpoints clamp `?limit=` to the cursor depth ceiling so
 * cursor pagination always advances when more rows exist (clients
 * asking above this would see `has_more: false` even with data
 * remaining). Held in the shared contract so the public schema and the
 * backend handler agree on the number.
 */
export const LIST_LIMIT_MAX = 500;

/** Fallback `limit` when the caller omits it. */
export const SEARCH_LIMIT_DEFAULT = 30;

/** Minimum query length below which the backend skips the hybrid search path. */
export const SEARCH_QUERY_MIN_LENGTH = 2;

/** Maximum query length accepted by the wire schemas. */
export const SEARCH_QUERY_MAX_LENGTH = 200;

/** Upper bound on `poster_ids` in `POST /api/events/batch`. */
export const BATCH_MAX_POSTER_IDS = 100;

// ----- HTTP cache headers ---------------------------------------------------
//
// Shared between the public events API (`routes/events.ts`) and the CLI
// read surface (`routes/cli/events.ts`) so cache TTLs cannot drift.

export const EVENTS_CACHE_MAX_AGE_SECONDS = 60;
export const EVENTS_CACHE_SWR_SECONDS = 300;

/** `Cache-Control` for search endpoints — never cached. */
export const SEARCH_CACHE_CONTROL = "no-store";

/** `Cache-Control` for private event-detail endpoints (authenticated caller). */
export const PRIVATE_EVENT_DETAIL_CACHE_CONTROL = "private, no-store";
