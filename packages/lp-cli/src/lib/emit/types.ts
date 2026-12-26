// Canonical `--json` envelope types for the read-only CLI.

export type SuccessCode =
  | "cities_listed"
  | "events_listed"
  | "event_show"
  | "config_printed"
  | "config_updated"
  | "config_reset";

export type FailureCode =
  | "not_found"
  | "server_error_5xx"
  | "validation_error_422"
  | "rate_limited_429"
  | "network_unreachable"
  | "usage_error"
  | "api_error_other";

export const FAILURE_CODES: readonly FailureCode[] = [
  "not_found",
  "server_error_5xx",
  "validation_error_422",
  "rate_limited_429",
  "network_unreachable",
  "usage_error",
  "api_error_other",
] as const;

export type NextActionType = "fix_input" | "retry" | "ask_human";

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
  humanText?: string;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};
