// Error → FailureEnvelope classifier.
//
// Dispatches in this order:
//   1. AuthFormatError (CLI-side auth-format violation, no HTTP).
//   2. CliApiError with a backend `code` field — consults `remedies.ts`
//      (post-WP-07 envelopes carry `code` on the wire).
//   3. CliApiError with `validation_issues[]` — promotes 422 to
//      `schema_invalid` with per-finding `next_action`.
//   4. CliApiError fallback by httpStatus class — covers legacy bodies
//      and any backend code not yet in the remedies table.
//   5. Network errors (TypeError, ECONN*, EAI*, …).
//   6. Generic Error / non-Error throwable.

import type { ValidationFinding } from "@localpulse/api-contracts";

import { EXIT } from "../../docs/flags";
import {
  CliApiError,
  extractApiErrorMessage,
  formatLoc,
} from "../api-response";
import { annotateFindings } from "../schema-finding-actions";
import { AuthFormatError, DevicePairingError } from "./errors";
import { authLoginNextAction } from "./prose";
import {
  lookupRemedy,
  readBackendCode,
  readBackendDetails,
  type Remedy,
} from "./remedies";
import type { FailureEnvelope } from "./types";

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
  // 1. Backend code path — preferred when WP-07-era backend sites
  //    populated `code` in the envelope.
  const backendCode = readBackendCode(error.body);
  if (backendCode) {
    const remedy = lookupRemedy(backendCode);
    if (remedy) return buildFromRemedy(error, backendCode, remedy);
  }

  // 2. Structured 422 with validation_issues[] — promotes regardless of
  //    backend code, so per-field findings reach the agent.
  if (error.httpStatus === 422 && error.body) {
    const promoted = promoteValidationIssues(error);
    if (promoted) return promoted;
  }

  // 3. DevicePairingError carries device-pairing-specific context that
  //    pre-dates the backend `code` taxonomy. Keep its branching even
  //    when no backend code matched.
  if (error instanceof DevicePairingError) {
    return classifyDevicePairing(error);
  }

  // 4. Bare httpStatus dispatch — legacy fallback.
  return classifyByHttpStatus(error);
}

function buildFromRemedy(
  error: CliApiError,
  backendCode: string,
  remedy: Remedy,
): FailureEnvelope {
  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;
  const ctx = {
    details: readBackendDetails(error.body),
    httpStatus: error.httpStatus,
    retryAfterSeconds: extractRetryAfterSeconds(error),
  };
  const extras = remedy.envelopeExtras?.(ctx) ?? {};
  return {
    ...extras,
    status: "failure",
    code: remedy.failureCode,
    message,
    next_action: remedy.nextAction(ctx),
    exit_code: remedy.exitCode,
    http_status: error.httpStatus,
    backend_code: backendCode,
  };
}

function classifyDevicePairing(error: DevicePairingError): FailureEnvelope {
  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;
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

function classifyByHttpStatus(error: CliApiError): FailureEnvelope {
  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;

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
  const detail =
    typeof body.detail === "string" ? body.detail : "Validation failed";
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
  if (
    typeof code === "string" &&
    /^(?:ECONN|ENOTFOUND|EAI|EADDR|EHOSTUNREACH|ENETUNREACH|ETIMEDOUT|ConnectionRefused|DNSError)/i.test(
      code,
    )
  ) {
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
    if (typeof raw === "number" && Number.isFinite(raw) && raw > 0)
      return Math.round(raw);
    if (typeof raw === "string") {
      const n = Number.parseInt(raw, 10);
      if (Number.isFinite(n) && n > 0) return n;
    }
  }
  return null;
}
