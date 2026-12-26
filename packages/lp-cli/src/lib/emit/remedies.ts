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
}

const askHuman = (reason: string, extras?: Record<string, unknown>): NextAction => ({
  action: "ask_human",
  reason,
  ...(extras ?? {}),
});

const REMEDIES: Readonly<Record<BackendErrorCode, Remedy>> = {
  poster_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () =>
      askHuman("id_unknown", { diagnostic_command: "localpulse events list --json" }),
  },
  event_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () =>
      askHuman("id_unknown", { diagnostic_command: "localpulse events list --json" }),
  },
  city_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () =>
      askHuman("city_unknown", { diagnostic_command: "localpulse cities --json" }),
  },
  draft_not_found: {
    failureCode: "not_found",
    exitCode: EXIT.not_found,
    nextAction: () => askHuman("id_unknown"),
  },
  duplicate_event: {
    failureCode: "api_error_other",
    exitCode: EXIT.general,
    nextAction: () => askHuman("duplicate"),
  },
  invalid_event_data: {
    failureCode: "validation_error_422",
    exitCode: EXIT.general,
    nextAction: () => ({ action: "fix_input", target_field: "event_data" }),
  },
  missing_draft_media: {
    failureCode: "validation_error_422",
    exitCode: EXIT.general,
    nextAction: () => ({ action: "fix_input", target_field: "media" }),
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

export function lookupRemedy(backendCode: string): Remedy | null {
  return REMEDIES[backendCode as BackendErrorCode] ?? null;
}

export function knownBackendCodes(): readonly string[] {
  return Object.keys(REMEDIES);
}
