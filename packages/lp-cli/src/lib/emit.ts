// Canonical `--json` error envelope for agent-friendly CLI output.
// Every failure path emits exactly one JSON document to stdout in JSON mode,
// or a human-readable line to stderr in human mode. The `kind` field is the
// stable contract — agents branch on it to decide retry / abandon / ask-human.
//
// Shape:
//   { ok: false, kind, message, exit_code, remedy?, ...ctx }

import { EXIT } from "../docs/flags";
import type { ValidationFinding } from "@localpulse/api-contracts";
import { CliApiError, extractApiErrorMessage } from "./api-response";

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
 *  Shared between `_shared.ts#runCreateAndUpload` and `drafts.ts#runDraftsLint`. */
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
  const humanLines = [`Event JSON failed validation: ${file}\n`];
  for (const finding of findings) {
    humanLines.push(`  ${finding.field}: ${finding.message}\n`);
  }
  emitError(
    {
      ...extra,
      ok: false,
      kind: "schema_invalid",
      message: `Event JSON failed validation: ${file}`,
      remedy: remedy ?? "Fix the reported fields and rerun `localpulse drafts lint`.",
      exit_code: EXIT.general,
      file,
      findings,
    },
    { jsonOutput, humanText: humanLines.join(""), stdout, stderr },
  );
}

export function classifyError(error: unknown): ErrorEnvelope {
  if (error instanceof CliApiError) {
    return classifyCliApiError(error);
  }

  if (isFetchFailure(error)) {
    return {
      ok: false,
      kind: "network_error",
      message: error.message,
      remedy: "Check network connectivity and `localpulse config`.",
      exit_code: EXIT.general,
    };
  }

  const message = error instanceof Error ? error.message : String(error);
  if (/\btoken\b/i.test(message)) {
    return {
      ok: false,
      kind: "auth_failed",
      message,
      remedy: "Run `localpulse auth login` or set LP_TOKEN.",
      exit_code: EXIT.auth,
    };
  }

  return {
    ok: false,
    kind: "usage_error",
    message,
    exit_code: EXIT.general,
  };
}

function classifyCliApiError(error: CliApiError): ErrorEnvelope {
  const message = error.body
    ? extractApiErrorMessage(error.body, error.message)
    : error.message;
  if (error.httpStatus === 401 || error.httpStatus === 403) {
    return {
      ok: false,
      kind: "auth_failed",
      message,
      remedy: "Run `localpulse auth login` or set LP_TOKEN.",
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
      remedy: "Transient backend issue. Retry after a short delay.",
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

function isFetchFailure(error: unknown): error is TypeError {
  return error instanceof TypeError && /fetch|network/i.test(error.message);
}
