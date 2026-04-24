// Canonical `--json` envelope for agent-friendly CLI output.
//
// Every stdout payload is either a `SuccessEnvelope` or a
// `FailureEnvelope` (see types below). The three failure signals
// (`status`, `code`, `next_action.action`) are deliberately redundant
// so a weakly-instructed agent that branches on any one of them still
// sees "not a success."
//
// Progress/warning events on stderr use `event:` and never carry
// `status` or `next_action` — they describe non-terminal signals, not
// outcomes.

import { EXIT } from "../docs/flags";
import type { ValidationFinding } from "@localpulse/api-contracts";
import { CliApiError, extractApiErrorMessage, formatLoc } from "./api-response";
import { getJsonOutput } from "./output-mode";
import { annotateFindings } from "./schema-finding-actions";

// Every success emission in the CLI commands should pick a code from
// this union. Agents can branch on `code` to distinguish `published`
// from `search_results` without parsing command-specific fields.
export type SuccessCode =
  | "published"
  | "draft_created"
  | "draft_read"
  | "draft_edited"
  | "draft_deleted"
  | "drafts_listed"
  | "lint_clean"
  | "lint_findings"
  | "edit_read"
  | "edit_applied"
  | "search_results"
  | "auth_ok"
  | "auth_anonymous"
  | "auth_logged_out"
  | "config_printed"
  | "config_updated"
  | "config_reset"
  | "dry_run_valid";

export type FailureCode =
  | "schema_invalid"
  | "audit_blocking"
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

export type NextAction = { action: string } & Record<string, unknown>;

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

/**
 * Thrown from auth flows where the failure mode is structurally about
 * authentication (missing token, bad format, interactive prompt declined
 * in non-TTY). `classifyError` detects this class explicitly and emits
 * an `auth_required` envelope — replaces the fragile `/\btoken\b/i`
 * message-regex heuristic that could demote unrelated errors.
 */
export class AuthFormatError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthFormatError";
  }
}

/**
 * Non-RFC failures that surface from the device-code polling path
 * (e.g. "Maximum active CLI tokens reached" → 409). Carries the HTTP
 * status so the envelope keeps the backend's distinction (4xx vs 5xx).
 */
export class DevicePairingError extends CliApiError {
  constructor(message: string, httpStatus: number) {
    super(message, { httpStatus });
    this.name = "DevicePairingError";
  }
}

export type EmitErrorOptions = {
  jsonOutput: boolean;
  /** Override the default human-mode stderr text. Defaults to `renderNextActionProse(envelope)`. */
  humanText?: string;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function emitError(envelope: FailureEnvelope, options: EmitErrorOptions): void {
  const stdoutStream = options.stdout ?? process.stdout;
  const stderrStream = options.stderr ?? process.stderr;
  if (options.jsonOutput) {
    stdoutStream.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stderrStream.write(options.humanText ?? renderNextActionProse(envelope));
  }
  process.exitCode = envelope.exit_code;
}

/** Emit a `schema_invalid` envelope for a failed `EventDraftData` validation.
 *  Shared between `_shared.ts#runCreateAndUpload` and `drafts.ts#runDraftsLint`.
 *  Each finding carries its own `next_action` (`fix_input`, `target_field`,
 *  optional `charter_section`) so agents can drive per-field repair. The
 *  top-level `next_action` mirrors the first finding. */
export function emitSchemaInvalid(params: {
  file: string;
  findings: ValidationFinding[];
  jsonOutput: boolean;
  extra?: Record<string, unknown>;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
}): void {
  const { file, findings, jsonOutput, extra, stdout, stderr } = params;
  const annotated = annotateFindings(findings);
  const humanLines = [`Event JSON failed validation: ${file}\n`];
  for (const finding of annotated) {
    humanLines.push(`  ${finding.field}: ${finding.message}\n`);
    if (finding.action) humanLines.push(`    -> ${finding.action}\n`);
  }
  const firstField = annotated[0]?.field ?? "unknown";
  const firstSection = annotated[0]?.next_action?.charter_section;
  const topAction: NextAction = {
    action: "fix_input",
    target_field: firstField,
    ...(firstSection ? { charter_section: firstSection } : {}),
  };
  emitError(
    {
      ...extra,
      status: "failure",
      code: "schema_invalid",
      // Always client-side schema validation by construction — the `"read"`
      // and `"server"` stages are emitted by direct `emitError` calls
      // (drafts-lint file-read error and `promoteValidationIssues`
      // respectively), never through this helper.
      stage: "schema",
      message: `Event JSON failed validation: ${file}`,
      next_action: topAction,
      exit_code: EXIT.general,
      file,
      findings: annotated,
    },
    { jsonOutput, humanText: humanLines.join(""), stdout, stderr },
  );
}

/**
 * Write a structured progress event to stderr when `--json` is active,
 * or a plain human line otherwise. The JSON form uses `event:` as the
 * discriminator to keep it distinct from the success/failure envelope
 * taxonomy on stdout. Non-terminal events never carry `status` or
 * `next_action` — they describe progress, not outcomes.
 *
 * `opts.jsonOutput` defaults to `getJsonOutput()` so helpers that run
 * before a specific command handler (config / credentials loaders) can
 * call `emitProgress` without threading the flag through.
 */
export function emitProgress(
  event: string,
  data: Record<string, unknown> = {},
  opts: {
    jsonOutput?: boolean;
    humanText?: string;
    stderr?: NodeJS.WritableStream;
  } = {},
): void {
  const jsonOutput = opts.jsonOutput ?? getJsonOutput();
  const stderrStream = opts.stderr ?? process.stderr;
  if (jsonOutput) {
    stderrStream.write(`${JSON.stringify({ event, ...data })}\n`);
    return;
  }
  stderrStream.write(opts.humanText ?? `${event}\n`);
}

/**
 * Warning counterpart to `emitProgress`. Events get a `warning.` prefix
 * so downstream filters can distinguish progress from warnings, and the
 * human-text default becomes `Warning: <event>`. Used by config /
 * credentials / pending-device loaders that can't emit a canonical
 * failure envelope (they run before the command handler) but must still
 * surface a structured signal in JSON mode.
 */
export function emitWarning(
  event: string,
  data: Record<string, unknown> = {},
  opts: {
    jsonOutput?: boolean;
    humanText?: string;
    stderr?: NodeJS.WritableStream;
  } = {},
): void {
  emitProgress(`warning.${event}`, data, {
    ...opts,
    humanText: opts.humanText ?? `Warning: ${event}\n`,
  });
}

export function classifyError(error: unknown): FailureEnvelope {
  if (error instanceof AuthFormatError) {
    return {
      status: "failure",
      code: "auth_required",
      message: error.message,
      next_action: authLoginNextAction(),
      exit_code: EXIT.auth,
    };
  }

  if (error instanceof CliApiError) {
    return classifyCliApiError(error);
  }

  if (isFetchFailure(error)) {
    return {
      status: "failure",
      code: "network_unreachable",
      message: error.message,
      next_action: {
        action: "ask_human",
        reason: "network",
      },
      exit_code: EXIT.general,
    };
  }

  const message = error instanceof Error ? error.message : String(error);
  return {
    status: "failure",
    code: "usage_error",
    message,
    next_action: {
      action: "ask_human",
      reason: "usage",
    },
    exit_code: EXIT.general,
  };
}

function classifyCliApiError(error: CliApiError): FailureEnvelope {
  // 422 with a structured `validation_issues[]` body promotes to
  // `schema_invalid` with per-field findings (matching the client-side
  // `drafts lint` shape), so agents can branch on the same `code`
  // regardless of which side caught the schema violation.
  if (error.httpStatus === 422 && error.body) {
    const promoted = promoteValidationIssues(error);
    if (promoted) return promoted;
  }

  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;

  if (error instanceof DevicePairingError) {
    // 5xx during device polling is an infrastructure failure, not an
    // auth problem. Route it to `server_error_5xx` so agents wait-and-retry.
    if (error.httpStatus >= 500) {
      return {
        status: "failure",
        code: "server_error_5xx",
        message,
        next_action: {
          action: "retry",
          retry_after_seconds: 30,
          source: "device_pairing",
        },
        exit_code: EXIT.server,
        http_status: error.httpStatus,
      };
    }
    return {
      status: "failure",
      code: "auth_device_pairing_failed",
      message,
      next_action: {
        action: "ask_human",
        reason: "pairing_limit",
      },
      exit_code: EXIT.auth,
      http_status: error.httpStatus,
      source: "device_pairing",
    };
  }

  if (error.httpStatus === 401 || error.httpStatus === 403) {
    return {
      status: "failure",
      code: "auth_token_invalid",
      message,
      next_action: authLoginNextAction(),
      exit_code: EXIT.auth,
      http_status: error.httpStatus,
    };
  }
  if (error.httpStatus === 404) {
    return {
      status: "failure",
      code: "not_found",
      message,
      next_action: { action: "ask_human", reason: "id_unknown" },
      exit_code: EXIT.not_found,
      http_status: 404,
    };
  }
  if (error.httpStatus === 429) {
    const retryAfter = extractRetryAfterSeconds(error);
    return {
      status: "failure",
      code: "rate_limited_429",
      message,
      next_action: {
        action: "retry",
        ...(retryAfter !== null ? { retry_after_seconds: retryAfter } : {}),
      },
      exit_code: EXIT.general,
      http_status: 429,
    };
  }
  if (error.httpStatus === 422) {
    // Bare 422 without structured `validation_issues[]` — promotion
    // failed. Keep the validation_error_422 code so agents still see
    // "fix your input" rather than "server/network error."
    return {
      status: "failure",
      code: "validation_error_422",
      message,
      next_action: {
        action: "fix_input",
        target_field: "unknown",
      },
      exit_code: EXIT.general,
      http_status: 422,
    };
  }
  if (error.httpStatus >= 500) {
    return {
      status: "failure",
      code: "server_error_5xx",
      message,
      next_action: { action: "retry", retry_after_seconds: 30 },
      exit_code: EXIT.server,
      http_status: error.httpStatus,
    };
  }
  return {
    status: "failure",
    code: "api_error_other",
    message,
    next_action: {
      action: "ask_human",
      reason: "unexpected_status",
    },
    exit_code: EXIT.general,
    http_status: error.httpStatus,
  };
}

/**
 * Extract structured `validation_issues` from a 422 body into a
 * `schema_invalid` envelope with per-field `findings[]`. Returns `null`
 * if the body isn't the structured 422 shape — caller falls back to
 * bare-422 handling.
 */
function promoteValidationIssues(error: CliApiError): FailureEnvelope | null {
  const body = error.body as Record<string, unknown> | undefined;
  if (!body) return null;
  const issues = Array.isArray(body.validation_issues)
    ? body.validation_issues
    : null;
  if (!issues || issues.length === 0) return null;

  const findings: ValidationFinding[] = [];
  for (const raw of issues) {
    if (!raw || typeof raw !== "object") continue;
    const issue = raw as Record<string, unknown>;
    const msg =
      typeof issue.msg === "string"
        ? issue.msg
        : typeof issue.message === "string"
          ? issue.message
          : "";
    findings.push({
      field: formatLoc(stripRequestLocationPrefix(issue.loc)),
      message: msg || "invalid value",
    });
  }
  if (findings.length === 0) return null;

  const annotated = annotateFindings(findings);
  const detail = typeof body.detail === "string" ? body.detail : "Validation failed";
  const firstField = annotated[0]?.field ?? "unknown";
  const firstSection = annotated[0]?.next_action?.charter_section;

  return {
    status: "failure",
    code: "schema_invalid",
    message: detail,
    next_action: {
      action: "fix_input",
      target_field: firstField,
      ...(firstSection ? { charter_section: firstSection } : {}),
    },
    exit_code: EXIT.general,
    http_status: error.httpStatus,
    findings: annotated,
    stage: "server",
  };
}

/**
 * Backend validation issues always prepend the request source
 * (`body` / `query` / `path`) to `loc`. Strip it so the field name
 * matches the client-side audit for the same violation.
 */
function stripRequestLocationPrefix(loc: unknown): unknown {
  if (!Array.isArray(loc) || loc.length === 0) return loc;
  const first = loc[0];
  if (first === "body" || first === "query" || first === "path") {
    return loc.slice(1);
  }
  return loc;
}

function isFetchFailure(error: unknown): error is Error {
  if (!(error instanceof Error)) return false;
  if (error instanceof TypeError && /fetch|network/i.test(error.message)) {
    return true;
  }
  const code = (error as Error & { code?: unknown }).code;
  if (typeof code === "string" && /^(?:ECONN|ENOTFOUND|EAI|EADDR|EHOSTUNREACH|ENETUNREACH|ETIMEDOUT|ConnectionRefused|DNSError)/i.test(code)) {
    return true;
  }
  return false;
}

function extractRetryAfterSeconds(error: CliApiError): number | null {
  const body = error.body as Record<string, unknown> | undefined;
  const candidates: unknown[] = [
    body?.retry_after,
    body?.retry_after_seconds,
    (body?.headers as Record<string, unknown> | undefined)?.["retry-after"],
  ];
  for (const raw of candidates) {
    if (typeof raw === "number" && Number.isFinite(raw) && raw > 0) return Math.round(raw);
    if (typeof raw === "string") {
      const n = Number.parseInt(raw, 10);
      if (Number.isFinite(n) && n > 0) return n;
    }
  }
  return null;
}

/** Shared `next_action` for every code whose remedy is "pair via device flow". */
export function authLoginNextAction(): NextAction {
  return {
    action: "fix_auth",
    command: "auth login --device",
  };
}

const ASK_HUMAN_REASON_PROSE: Record<string, string> = {
  id_unknown: "Resource ID not found. Ask the human to verify.",
  network: "Network unreachable. Ask the human about api_url / VPN.",
  pairing_limit:
    "Device pairing rejected. Ask the human to revoke an unused CLI token at https://localpulse.nl/dev.",
  usage: "Usage error. Run `localpulse --help` or `localpulse <cmd> --help`.",
  unexpected_status: "Request rejected by the backend; see `message`.",
};

/**
 * Render the one-line human-mode message for a failure envelope. Called
 * by `emitError` when no `humanText` override is passed. An unknown
 * `action` falls back to a generic pointer so a new variant never
 * silently prints a bare `message` with no repair hint.
 */
export function renderNextActionProse(envelope: FailureEnvelope): string {
  const na = envelope.next_action;
  const action = typeof na.action === "string" ? na.action : "";
  const detail = describeAction(na, action);
  return `Error: ${envelope.message}\n  -> ${detail}\n`;
}

function describeAction(na: NextAction, action: string): string {
  switch (action) {
    case "skip": {
      const url = typeof na.existing_url === "string" ? na.existing_url : null;
      const reason = typeof na.reason === "string" ? na.reason : "skip";
      if (reason === "duplicate") {
        return url
          ? `Duplicate event — already at ${url}. Do not retry.`
          : `Duplicate event — already published. Do not retry.`;
      }
      return `Skip: ${reason}.`;
    }
    case "fix_input": {
      const field = typeof na.target_field === "string" ? na.target_field : "input";
      const section = typeof na.charter_section === "string" ? na.charter_section : null;
      return section
        ? `Fix field \`${field}\`. See \`localpulse drafts guide --section ${section}\`.`
        : `Fix field \`${field}\` and rerun.`;
    }
    case "fix_poster": {
      const reason = typeof na.reason === "string" ? na.reason : "invalid";
      return `Replace the poster image (${reason}) and rerun.`;
    }
    case "fix_audit": {
      return `Audit blocked. Fix the reported findings and rerun \`localpulse drafts lint\` before retrying publish.`;
    }
    case "fix_auth": {
      const cmd = typeof na.command === "string" ? na.command : "auth login --device";
      return `Authenticate first: run \`localpulse ${cmd}\`.`;
    }
    case "pair_device": {
      const url = typeof na.verification_uri_complete === "string" ? na.verification_uri_complete : "";
      return url
        ? `Share this URL with the human for approval, then rerun: ${url}`
        : `Share the device-code URL with the human for approval, then rerun.`;
    }
    case "retry": {
      const secs = typeof na.retry_after_seconds === "number" ? na.retry_after_seconds : null;
      return secs !== null
        ? `Transient failure — wait ${secs}s and retry once.`
        : `Transient failure — retry once after a short delay.`;
    }
    case "ask_human": {
      const reason = typeof na.reason === "string" ? na.reason : "unknown";
      return ASK_HUMAN_REASON_PROSE[reason] ?? `Ask the human: ${reason}.`;
    }
    case "fix_file": {
      const path = typeof na.path === "string" ? na.path : "file";
      const reason = typeof na.reason === "string" ? na.reason : "read_error";
      return `Cannot read ${path} (${reason}). Fix the file and rerun.`;
    }
    default:
      return `See \`next_action\` for the next step.`;
  }
}
