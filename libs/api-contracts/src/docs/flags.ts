import type { EnvVar, ExitCode, Flag } from "./types";

export const GLOBAL_FLAGS: Flag[] = [
  { name: "--help", description: "Show help" },
  { name: "--version", description: "Show version" },
  { name: "--json", description: "Output structured JSON (supported by all commands)" },
  {
    name: "--quiet",
    description:
      "One bare value per stdout line (IDs / URLs) for `xargs` and `while read` pipelines. Short form: `-q`. JSON wins if both `--json` and `--quiet` are passed.",
  },
];

// Named exit-code constants for CLI emit sites. `EXIT_CODES` below is the
// human-facing table rendered by `--help`, `/dev`, and well-known skill docs.
export const EXIT = {
  ok: 0,
  general: 1,
  auth: 2,
  server: 3,
  pairing: 4,
  duplicate: 5,
  not_found: 6,
} as const;
export type ExitCodeNumber = (typeof EXIT)[keyof typeof EXIT];

export const EXIT_CODES: ExitCode[] = [
  { code: "0", meaning: "Success" },
  { code: "1", meaning: "General or validation error" },
  { code: "2", meaning: "Authentication error (401/403)" },
  { code: "3", meaning: "Server error (5xx)" },
  {
    code: "4",
    meaning:
      "Authentication pairing required — non-TTY invocation with no credentials; stderr prints a verification URL, exit status signals the caller to forward it to a human and rerun the same command after approval",
  },
  {
    code: "5",
    meaning:
      "Duplicate event — publish detected a matching event already exists; do not retry, use the returned URL or edit the existing event instead",
  },
  {
    code: "6",
    meaning:
      "Resource not found — the requested ID does not exist; do not substitute a different ID, ask the human to verify",
  },
];

export const ENV_VARS: EnvVar[] = [
  { name: "LP_TOKEN", description: "Override stored auth token" },
  { name: "LP_API_URL", description: "Override API base URL (highest priority)" },
  {
    name: "XDG_CONFIG_HOME",
    description: "Override config directory (default ~/.config)",
  },
];
