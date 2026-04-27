// Canonical `--json` envelope types for agent-friendly CLI output.
//
// Every stdout payload is either a `SuccessEnvelope` or a
// `FailureEnvelope`. The three failure signals (`status`, `code`,
// `next_action.action`) are deliberately redundant so a weakly-instructed
// agent that branches on any one of them still sees "not a success."
//
// Progress/warning events on stderr use `event:` and never carry
// `status` or `next_action` — they describe non-terminal signals, not
// outcomes.

// Every success emission in the CLI commands should pick a code from
// this union. Agents can branch on `code` to distinguish `published`
// from `search_results` without parsing command-specific fields.
export type SuccessCode =
  | "published"
  | "draft_created"
  | "draft_reused"
  | "draft_read"
  | "draft_edited"
  | "draft_deleted"
  | "draft_already_absent"
  | "drafts_listed"
  | "drafts_batch_deleted"
  | "lint_clean"
  | "lint_findings"
  | "guide_emitted"
  | "event_show"
  | "edit_applied"
  | "search_results"
  | "auth_ok"
  | "auth_anonymous"
  | "auth_logged_out"
  | "config_printed"
  | "config_updated"
  | "config_reset"
  | "dry_run_valid";

/**
 * Discriminator on `code: "dry_run_valid"` envelopes. `"draft"` and
 * `"event"` carry `changes[]` from the edit dry-run; `"drafts.delete"`
 * carries `would_delete[]`. `"drafts.create"` is the publish/create
 * pre-upload validation envelope (richer payload — `audit`,
 * `publishable`, `title`, etc.).
 */
export type DryRunTarget = "draft" | "event" | "drafts.delete" | "drafts.create";

export type FailureCode =
  | "schema_invalid"
  | "audit_blocking"
  | "poster_slop"
  | "duplicate_already_published"
  | "draft_not_found"
  | "not_found"
  | "auth_required"
  | "auth_token_invalid"
  | "auth_device_pairing_required"
  | "auth_device_pairing_failed"
  | "server_error_5xx"
  | "validation_error_422"
  | "rate_limited_429"
  | "network_unreachable"
  | "usage_error"
  | "api_error_other";

export const FAILURE_CODES: readonly FailureCode[] = [
  "schema_invalid",
  "audit_blocking",
  "poster_slop",
  "duplicate_already_published",
  "draft_not_found",
  "not_found",
  "auth_required",
  "auth_token_invalid",
  "auth_device_pairing_required",
  "auth_device_pairing_failed",
  "server_error_5xx",
  "validation_error_422",
  "rate_limited_429",
  "network_unreachable",
  "usage_error",
  "api_error_other",
] as const;

/**
 * Vocabulary for `next_action.action`. Per-command unions in
 * `commands/*.ts` use the same string-literal subset; the shared layer
 * pins the universe so `prose.ts#describeAction` gets exhaustiveness
 * checking and a typo (`"fix_audh"`) is a compile error rather than a
 * silent fall-through to the default branch.
 */
export type NextActionType =
  | "skip"
  | "fix_input"
  | "fix_poster"
  | "fix_audit"
  | "fix_auth"
  | "fix_file"
  | "pair_device"
  | "retry"
  | "ask_human";

export type NextAction = { action: NextActionType } & Record<string, unknown>;

export type SuccessEnvelope = {
  status: "success";
  code: SuccessCode;
} & Record<string, unknown>;

export type FailureEnvelope = {
  status: "failure";
  code: FailureCode;
  message: string;
  next_action: NextAction;
  exit_code: number;
} & Record<string, unknown>;

export type Envelope = SuccessEnvelope | FailureEnvelope;

export type EmitErrorOptions = {
  jsonOutput: boolean;
  /** Override the default human-mode stderr text. Defaults to `formatNextActionProse(envelope)`. */
  humanText?: string;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};
