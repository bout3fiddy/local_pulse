/**
 * Single source of truth for backend `code` values that ride the
 * structured-error envelope (`{ detail: { code, ... } }`) or the
 * top-level `code` field on simple errors.
 *
 * Lives in `@localpulse/api-contracts` (not the backend) so both the
 * backend AND the CLI can import from one place: the backend's drift
 * test asserts every emitted code is allowlisted; the CLI's drift test
 * asserts every allowlisted code has a remedy mapping in
 * `packages/lp-cli/src/lib/emit/remedies.ts`.
 *
 * Adding a new code:
 *   1. Append it here.
 *   2. Add a row in `services/backend/AGENTS.md` § Error message discipline.
 *   3. Add a remedy entry in `packages/lp-cli/src/lib/emit/remedies.ts`.
 * Drift tests on both sides enforce all three updates land together.
 *
 * Discipline: codes describe WHAT failed and the resource state — they
 * are consumer-agnostic. CLI-shaped recovery prose (`localpulse <cmd>`,
 * `LP_TOKEN`) lives ONLY in the CLI's `remedies.ts`. SPA / MCP map the
 * same codes through their own remedy tables.
 */

export const BACKEND_ERROR_CODES = [
  // RFC 8628 device-flow polling errors (auth-device.ts).
  "authorization_pending",
  "slow_down",
  "access_denied",
  "expired_token",

  // Auth — header / token / verifier failures.
  "auth_header_missing",
  "auth_header_malformed",
  "auth_token_invalid",
  "auth_token_incomplete",
  "auth_user_deleted",
  "auth_infrastructure_failed",
  "auth_jwt_required",

  // Account / CLI-token state.
  "account_not_found_for_pairing",
  "cli_token_quota_full",

  // Resource ownership / state.
  "poster_owner_mismatch",
  "poster_not_editable_state",
  "poster_not_found",
  "event_not_found",
  "media_not_found",
  "entity_not_found",

  // Drafts / publish typed errors.
  "draft_not_found",
  "draft_media_not_found",
  "duplicate_event",
  "invalid_event_data",
  "missing_draft_media",
  "publish_error",
] as const;

export type BackendErrorCode = (typeof BACKEND_ERROR_CODES)[number];
