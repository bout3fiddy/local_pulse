// Backend `code` → CLI `next_action` mapping.
//
// The CLI is the only place that knows about CLI commands in failure
// paths. The backend emits cause-only messages with stable machine
// codes (`@localpulse/api-contracts/error/codes`); this table builds
// the CLI-flavored `next_action` payload (with `command`,
// `diagnostic_command`, `edit_command`, etc.) per code.
//
// Adding a new backend code:
//   1. Append to `BACKEND_ERROR_CODES` in api-contracts.
//   2. Add a row in `services/backend/AGENTS.md` § Error message discipline.
//   3. Add a `REMEDIES` entry here.
// The CLI drift test (`remedies.test.ts`) fails CI when (1) and (3)
// drift apart.

import type { BackendErrorCode } from "@localpulse/api-contracts";

import { EXIT } from "../../docs/flags";
import type { FailureCode, NextAction } from "./types";

export interface RemedyContext {
  readonly details: Record<string, unknown> | undefined;
  readonly httpStatus: number;
  readonly retryAfterSeconds: number | null;
}

export interface Remedy {
  readonly failureCode: FailureCode;
  readonly exitCode: number;
  nextAction(ctx: RemedyContext): NextAction;
  /**
   * Optional envelope-level fields to spread alongside `next_action`.
   * Used for redundancy mirrors (e.g. the duplicate-event envelope's
   * top-level `published_new: false` + `existing_*` fields, which the
   * WP-06 envelope contract pins as triple-redundant signals).
   */
  envelopeExtras?(ctx: RemedyContext): Record<string, unknown>;
}

function detailString(
  details: Record<string, unknown> | undefined,
  key: string,
): string | null {
  if (!details) return null;
  const v = details[key];
  return typeof v === "string" ? v : null;
}

const REMEDIES: Readonly<Record<BackendErrorCode, Remedy>> = {
  // ── RFC 8628 device pairing ────────────────────────────────────────────
  authorization_pending: {
    failureCode: "auth_device_pairing_required",
    exitCode: EXIT.auth,
    nextAction: () => ({ action: "pair_device", reason: "pending_approval" }),
  },
  slow_down: {
    failureCode: "rate_limited_429",
    exitCode: EXIT.general,
    nextAction: (ctx) => ({
      action: "retry",
      retry_after_seconds: ctx.retryAfterSeconds ?? 5,
      reason: "poll_too_fast",
    }),
  },
  access_denied: {
    failureCode: "auth_device_pairing_failed",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "operator_denied",
    }),
  },
  expired_token: {
    failureCode: "auth_device_pairing_failed",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "pairing_expired",
    }),
  },

  // ── Auth header / token / verifier ─────────────────────────────────────
  auth_header_missing: {
    failureCode: "auth_required",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      env_var: "LP_TOKEN",
      reason: "no_auth_header",
    }),
  },
  auth_header_malformed: {
    failureCode: "auth_required",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "header_malformed",
    }),
  },
  auth_token_invalid: {
    failureCode: "auth_token_invalid",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "expired_or_revoked",
    }),
  },
  auth_token_incomplete: {
    failureCode: "auth_token_invalid",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "missing_email_claim",
    }),
  },
  auth_user_deleted: {
    failureCode: "auth_token_invalid",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "fix_auth",
      command: "auth login --device",
      reason: "user_deleted",
    }),
  },
  auth_infrastructure_failed: {
    failureCode: "server_error_5xx",
    exitCode: EXIT.server,
    nextAction: (ctx) => ({
      action: "retry",
      retry_after_seconds: ctx.retryAfterSeconds ?? 30,
      reason: "auth_infrastructure",
    }),
  },
  auth_jwt_required: {
    failureCode: "auth_token_invalid",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "ask_human",
      reason: "jwt_required",
      // CLI-token cannot self-rotate; human must complete web sign-in.
    }),
  },

  // ── Account / CLI-token state ──────────────────────────────────────────
  account_not_found_for_pairing: {
    failureCode: "auth_required",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "ask_human",
      reason: "web_signin_required",
    }),
  },
  cli_token_quota_full: {
    failureCode: "auth_device_pairing_failed",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "ask_human",
      reason: "pairing_limit",
    }),
  },

  // ── Resource ownership / state ─────────────────────────────────────────
  poster_owner_mismatch: {
    failureCode: "auth_token_invalid",
    exitCode: EXIT.auth,
    nextAction: () => ({
      action: "ask_human",
      reason: "wrong_account",
      diagnostic_command: "localpulse auth status",
    }),
  },
  poster_not_editable_state: {
    failureCode: "api_error_other",
    exitCode: EXIT.general,
    nextAction: () => ({
      action: "ask_human",
      reason: "poster_not_ready",
      diagnostic_command: "localpulse drafts list --json",
    }),
  },
  poster_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () => ({
      action: "ask_human",
      reason: "id_unknown",
      diagnostic_command: "localpulse search",
    }),
  },
  event_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () => ({
      action: "ask_human",
      reason: "id_unknown",
      diagnostic_command: "localpulse search",
    }),
  },
  media_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () => ({
      action: "ask_human",
      reason: "id_unknown",
    }),
  },
  entity_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () => ({
      action: "ask_human",
      reason: "id_unknown",
    }),
  },

  // ── Drafts / publish ───────────────────────────────────────────────────
  draft_not_found: {
    failureCode: "draft_not_found",
    exitCode: EXIT.not_found,
    nextAction: (ctx) => {
      const draftId = detailString(ctx.details, "draft_id");
      return {
        action: "ask_human",
        reason: "id_unknown",
        diagnostic_command: "localpulse drafts list --json",
        ...(draftId ? { draft_id: draftId } : {}),
      };
    },
  },
  draft_media_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: (ctx) => {
      const draftId = detailString(ctx.details, "draft_id");
      const mediaId =
        detailString(ctx.details, "media_id") ??
        detailString(ctx.details, "missing_media_id");
      return {
        action: "ask_human",
        reason: "media_id_unknown",
        diagnostic_command: "localpulse drafts list --json",
        ...(draftId ? { draft_id: draftId } : {}),
        ...(mediaId ? { media_id: mediaId } : {}),
      };
    },
  },
  duplicate_event: {
    failureCode: "duplicate_already_published",
    exitCode: EXIT.duplicate,
    nextAction: (ctx) => {
      const posterId = detailString(ctx.details, "poster_id") ?? "unknown";
      const eventUrl = detailString(ctx.details, "event_url");
      return {
        action: "skip",
        reason: "duplicate",
        existing_resource_id: posterId,
        existing_url: eventUrl,
        edit_command: `localpulse edit ${posterId}`,
      };
    },
    envelopeExtras: (ctx) => {
      const posterId = detailString(ctx.details, "poster_id") ?? "unknown";
      const eventUrl = detailString(ctx.details, "event_url");
      // Three redundant signals pinned by the WP-06 envelope contract:
      // `status: "failure"` + `code: "duplicate_already_published"` +
      // `published_new: false`. Mirroring `existing_resource_id` and
      // `existing_event_url` to the top level lets agents read them
      // without descending into `next_action`.
      return {
        published_new: false,
        existing_resource_id: posterId,
        existing_event_url: eventUrl,
      };
    },
  },
  invalid_event_data: {
    failureCode: "schema_invalid",
    exitCode: EXIT.general,
    nextAction: () => ({
      action: "fix_input",
      target_field: "event_data",
      diagnostic_command: "localpulse drafts lint <event.json>",
    }),
  },
  missing_draft_media: {
    failureCode: "schema_invalid",
    exitCode: EXIT.general,
    nextAction: () => ({
      action: "fix_input",
      target_field: "media",
      reason: "no_media_attached",
      diagnostic_command: "localpulse publish event.json poster.jpg",
    }),
  },
  publish_error: {
    failureCode: "server_error_5xx",
    exitCode: EXIT.server,
    nextAction: (ctx) => ({
      action: "retry",
      retry_after_seconds: ctx.retryAfterSeconds ?? 30,
    }),
  },
};

/**
 * Look up a remedy. Returns `null` for unknown backend codes — the
 * caller (classify.ts) falls back to its httpStatus-based default.
 */
export function lookupRemedy(backendCode: string): Remedy | null {
  return REMEDIES[backendCode as BackendErrorCode] ?? null;
}

/** Exposed for the drift test (`remedies.test.ts`) to assert coverage. */
export function knownBackendCodes(): readonly string[] {
  return Object.keys(REMEDIES);
}

/**
 * Read a backend `code` from a CliApiError body. Two shapes:
 *   - `{ detail: "string", code: "..." }`        (codedError)
 *   - `{ detail: { code: "...", message?, details? } }`  (structuredError)
 */
export function readBackendCode(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const b = body as Record<string, unknown>;
  if (typeof b.code === "string") return b.code;
  if (b.detail && typeof b.detail === "object") {
    const inner = (b.detail as Record<string, unknown>).code;
    if (typeof inner === "string") return inner;
  }
  return null;
}

/** Read the structured `details` payload from a CliApiError body. */
export function readBackendDetails(
  body: unknown,
): Record<string, unknown> | undefined {
  if (!body || typeof body !== "object") return undefined;
  const detail = (body as Record<string, unknown>).detail;
  if (!detail || typeof detail !== "object") return undefined;
  const details = (detail as Record<string, unknown>).details;
  if (!details || typeof details !== "object") return undefined;
  return details as Record<string, unknown>;
}
