/**
 * Single source of truth for backend `code` values that ride the
 * structured-error envelope (`{ detail: { code, ... } }`) or the
 * top-level `code` field on simple errors.
 *
 * Three downstream consumers:
 *   1. `services/publish/errors.ts` — typed `PublishErrorCode` union.
 *   2. `shared/error-responses.drift.test.ts` — runtime allowlist.
 *   3. `services/backend/AGENTS.md` § Error message discipline —
 *      agent-facing taxonomy table (manual mirror; drift test enforces
 *      that allowlist ↔ taxonomy stays in sync).
 *
 * Adding a new code: append it here AND add a row in the AGENTS.md
 * taxonomy table in the same commit.
 */

export const BACKEND_ERROR_CODES = [
  // RFC 8628 device-flow polling errors (auth-device.ts).
  "authorization_pending",
  "slow_down",
  "access_denied",
  "expired_token",
  // Drafts / publish typed errors.
  "draft_not_found",
  "draft_media_not_found",
  "duplicate_event",
  "invalid_event_data",
  "missing_draft_media",
  "publish_error",
] as const;

export type BackendErrorCode = (typeof BACKEND_ERROR_CODES)[number];
