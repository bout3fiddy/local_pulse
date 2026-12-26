/**
 * Single source of truth for backend `code` values that ride the
 * structured-error envelope (`{ detail: { code, ... } }`) or the
 * top-level `code` field on simple errors.
 */

export const BACKEND_ERROR_CODES = [
  // Resource lookup failures.
  "poster_not_found",
  "event_not_found",
  "city_not_found",

  // Local publish pipeline typed errors (used by local-only lp-write).
  "draft_not_found",
  "duplicate_event",
  "invalid_event_data",
  "missing_draft_media",
  "publish_error",
] as const;

export type BackendErrorCode = (typeof BACKEND_ERROR_CODES)[number];
