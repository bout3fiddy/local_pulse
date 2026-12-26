import { EXIT } from "../../docs/flags";
import {
  CliApiError,
  extractApiErrorMessage,
  readBackendCode,
  readBackendDetails,
} from "../wire/api-response";
import { lookupRemedy, type Remedy } from "./remedies";
import type { FailureEnvelope } from "./types";

export function classifyError(error: unknown): FailureEnvelope {
  if (error instanceof CliApiError) {
    return classifyCliApiError(error);
  }

  if (isFetchFailure(error)) {
    return {
      status: "failure",
      code: "network_unreachable",
      message: error.message,
      next_action: { action: "ask_human", reason: "network" },
      exit_code: EXIT.general,
    };
  }

  const message = error instanceof Error ? error.message : String(error);
  return {
    status: "failure",
    code: "usage_error",
    message,
    next_action: { action: "ask_human", reason: "usage" },
    exit_code: EXIT.general,
  };
}

function classifyCliApiError(error: CliApiError): FailureEnvelope {
  const backendCode = readBackendCode(error.body);
  if (backendCode) {
    const remedy = lookupRemedy(backendCode);
    if (remedy) return buildFromRemedy(error, backendCode, remedy);
  }

  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;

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
      next_action: { action: "fix_input", target_field: "query" },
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
    next_action: { action: "ask_human", reason: "unexpected_status" },
    exit_code: EXIT.general,
    http_status: error.httpStatus,
  };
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
  return {
    status: "failure",
    code: remedy.failureCode,
    message,
    next_action: remedy.nextAction(ctx),
    exit_code: remedy.exitCode,
    http_status: error.httpStatus,
    backend_code: backendCode,
  };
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
    if (typeof raw === "number" && Number.isFinite(raw) && raw > 0) {
      return Math.round(raw);
    }
    if (typeof raw === "string") {
      const n = Number.parseInt(raw, 10);
      if (Number.isFinite(n) && n > 0) return n;
    }
  }
  return null;
}
