// Canonical `--json` error envelope for agent-friendly CLI output.
// Every failure path emits exactly one JSON document to stdout in JSON mode,
// or a human-readable line to stderr in human mode. The `kind` field is the
// stable contract — agents branch on it to decide retry / abandon / ask-human.
//
// Shape:
//   { ok: false, kind, message, exit_code, remedy?, ...ctx }

import { EXIT } from "../docs/flags";
import type { ValidationFinding } from "@localpulse/api-contracts";
import { CliApiError, extractApiErrorMessage, formatLoc } from "./api-response";
import { buildStaticAuthRemedy } from "./auth-remedy";
import { getJsonOutput } from "./output-mode";
import { annotateFindings } from "./schema-finding-actions";

export type ErrorKind =
  | "schema_invalid"
  | "audit_blocking"
  | "duplicate_event"
  | "draft_not_found"
  | "not_found"
  | "pairing_required"
  | "auth_failed"
  | "api_error"
  | "network_error"
  | "usage_error";

/**
 * Thrown from auth flows where the failure mode is structurally about
 * authentication (missing token, bad format, interactive prompt declined
 * in non-TTY). `classifyError` detects this class explicitly and emits
 * an `auth_failed` envelope — replaces the fragile `/\btoken\b/i`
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
 * status so the envelope keeps the backend's distinction (4xx vs 5xx)
 * while emitting a pairing-aware remedy.
 */
export class DevicePairingError extends CliApiError {
  constructor(message: string, httpStatus: number) {
    super(message, { httpStatus });
    this.name = "DevicePairingError";
  }
}

export type ErrorEnvelope = {
  ok: false;
  kind: ErrorKind;
  message: string;
  remedy?: string;
  exit_code: number;
  [extra: string]: unknown;
};

export type EmitErrorOptions = {
  jsonOutput: boolean;
  /** Override the default "Error: <message>\n" written to stderr in human mode. */
  humanText?: string;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function emitError(envelope: ErrorEnvelope, options: EmitErrorOptions): void {
  const stdoutStream = options.stdout ?? process.stdout;
  const stderrStream = options.stderr ?? process.stderr;
  if (options.jsonOutput) {
    stdoutStream.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stderrStream.write(options.humanText ?? `Error: ${envelope.message}\n`);
  }
  process.exitCode = envelope.exit_code;
}

/** Emit a `schema_invalid` envelope for a failed `EventDraftData` validation.
 *  Shared between `_shared.ts#runCreateAndUpload` and `drafts.ts#runDraftsLint`.
 *  Findings are passed through `annotateFindings` so each carries a
 *  `drafts guide --section …` pointer when the field prefix matches a
 *  charter section — same teaching surface as server-side 422 promotion. */
export function emitSchemaInvalid(params: {
  file: string;
  findings: ValidationFinding[];
  jsonOutput: boolean;
  remedy?: string;
  extra?: Record<string, unknown>;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
}): void {
  const { file, findings, jsonOutput, remedy, extra, stdout, stderr } = params;
  const annotated = annotateFindings(findings);
  const humanLines = [`Event JSON failed validation: ${file}\n`];
  for (const finding of annotated) {
    humanLines.push(`  ${finding.field}: ${finding.message}\n`);
    if (finding.action) humanLines.push(`    -> ${finding.action}\n`);
  }
  emitError(
    {
      ...extra,
      ok: false,
      kind: "schema_invalid",
      // Always client-side schema validation by construction — the `"read"`
      // and `"server"` stages are emitted by direct `emitError` calls
      // (drafts-lint file-read error and `promoteValidationIssues`
      // respectively), never through this helper. Setting it here keeps
      // the documented `stage` contract intact for every caller.
      stage: "schema",
      message: `Event JSON failed validation: ${file}`,
      remedy: remedy ?? "Fix the reported fields and rerun `localpulse drafts lint`.",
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
 * discriminator to keep it distinct from the error-envelope taxonomy
 * (which uses `kind:`). Agents piping stderr can parse JSONL; humans
 * see readable lines.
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
 * error envelope (they run before the command handler) but must still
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

export function classifyError(error: unknown): ErrorEnvelope {
  if (error instanceof AuthFormatError) {
    return {
      ok: false,
      kind: "auth_failed",
      message: error.message,
      remedy: buildStaticAuthRemedy(),
      exit_code: EXIT.auth,
    };
  }

  if (error instanceof CliApiError) {
    return classifyCliApiError(error);
  }

  if (isFetchFailure(error)) {
    return {
      ok: false,
      kind: "network_error",
      message: error.message,
      remedy:
        "Verify the target is reachable. Check `localpulse config` (the current API URL) and ask the human whether a local backend is supposed to be running, or whether there's a proxy / VPN in the way. Do not retry blindly.",
      exit_code: EXIT.general,
    };
  }

  const message = error instanceof Error ? error.message : String(error);
  return {
    ok: false,
    kind: "usage_error",
    message,
    remedy:
      "Run `localpulse --help` for the command list, or `localpulse <cmd> --help` for flags and usage.",
    exit_code: EXIT.general,
  };
}

function classifyCliApiError(error: CliApiError): ErrorEnvelope {
  // 422 with a structured `validation_issues[]` body promotes to
  // `schema_invalid` with per-field findings (matching the client-side
  // `drafts lint` shape), so agents can branch on the same `kind`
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
    // auth problem. Route it to `api_error` with the retry remedy so
    // agents wait-and-retry instead of chasing a re-auth/revoke path.
    if (error.httpStatus >= 500) {
      return {
        ok: false,
        kind: "api_error",
        message,
        remedy:
          "Transient backend issue during device pairing. Wait ~30 seconds and retry once; escalate to the human if it recurs.",
        exit_code: EXIT.server,
        http_status: error.httpStatus,
        source: "device_pairing",
      };
    }
    return {
      ok: false,
      kind: "auth_failed",
      message,
      remedy: `${buildStaticAuthRemedy()} The backend rejected the pairing attempt — if it mentions "Maximum active CLI tokens", revoke an unused token at https://localpulse.nl/dev and retry.`,
      exit_code: EXIT.auth,
      http_status: error.httpStatus,
      source: "device_pairing",
    };
  }

  if (error.httpStatus === 401 || error.httpStatus === 403) {
    return {
      ok: false,
      kind: "auth_failed",
      message,
      remedy: buildStaticAuthRemedy(),
      exit_code: EXIT.auth,
      http_status: error.httpStatus,
    };
  }
  if (error.httpStatus === 404) {
    return {
      ok: false,
      kind: "not_found",
      message,
      remedy: "Verify the ID. If it is wrong, correct it; if it is missing, ask the human.",
      exit_code: EXIT.not_found,
      http_status: 404,
    };
  }
  if (error.httpStatus >= 500) {
    return {
      ok: false,
      kind: "api_error",
      message,
      remedy: "Transient backend issue. Wait ~30 seconds and retry once; escalate to the human if it recurs.",
      exit_code: EXIT.server,
      http_status: error.httpStatus,
    };
  }
  return {
    ok: false,
    kind: "api_error",
    message,
    remedy: "Request rejected by the backend; see `message`.",
    exit_code: EXIT.general,
    http_status: error.httpStatus,
  };
}

/**
 * Extract structured `validation_issues` from a 422 body into a
 * `schema_invalid` envelope with per-field `findings[]`. Returns `null`
 * if the body isn't the structured 422 shape — caller falls back to the
 * legacy `api_error` treatment.
 *
 * Intentionally reads the raw `validation_issues` array directly
 * (bypasses `extractApiErrorMessage`, which folds issues into the
 * rendered `message` string). The `message` on the promoted envelope
 * keeps only the high-level `detail` header so the per-issue data lives
 * exclusively on `findings[]`.
 */
function promoteValidationIssues(error: CliApiError): ErrorEnvelope | null {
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

  return {
    ok: false,
    kind: "schema_invalid",
    message: detail,
    remedy: "Fix the reported fields and rerun the command. `localpulse drafts lint <file>` offline-validates before you publish.",
    exit_code: EXIT.general,
    http_status: error.httpStatus,
    findings: annotated,
    stage: "server",
  };
}

/**
 * Backend validation issues always prepend the request source
 * (`body` / `query` / `path`) to `loc` — see
 * `services/backend/src/middleware/validate.ts#zodIssuesToValidationDetail`.
 * That prefix defeats the anchored patterns in `annotateFindings`
 * (`/^description_paragraphs/`, `/^venue_name/`, …), so server-side
 * findings drift away from the `drafts lint` teaching surface. Strip
 * the leading segment here so the field name agents see matches the
 * one the client-side audit emits for the same violation.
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
  // Node / browser runtimes: TypeError from fetch() itself.
  if (error instanceof TypeError && /fetch|network/i.test(error.message)) {
    return true;
  }
  // Bun: plain Error with a `.code` like `ConnectionRefused`, `DNSError`,
  // `ENOTFOUND`, or `EADDRNOTAVAIL`. These messages are agent-unfriendly
  // on their own ("Unable to connect. Is the computer able to access the
  // url?") but are true network errors — classify them consistently so
  // the envelope carries the `network_error` remedy pointing at
  // `localpulse config` and the human.
  const code = (error as Error & { code?: unknown }).code;
  if (typeof code === "string" && /^(?:ECONN|ENOTFOUND|EAI|EADDR|EHOSTUNREACH|ENETUNREACH|ETIMEDOUT|ConnectionRefused|DNSError)/i.test(code)) {
    return true;
  }
  return false;
}
