import type { EnvVar, ExitCode, Flag } from "./types";

export const GLOBAL_FLAGS: Flag[] = [
  { name: "--help", description: "Show help" },
  { name: "--version", description: "Show version" },
  { name: "--json", description: "Output structured JSON (supported by all commands)" },
  {
    name: "--quiet",
    description:
      "One bare value per stdout line (IDs / slugs / URLs) for piping. Short form: `-q`. JSON wins if both `--json` and `--quiet` are passed.",
  },
];

// Named exit-code constants for CLI emit sites.
export const EXIT = {
  ok: 0,
  general: 1,
  server: 3,
  not_found: 6,
} as const;
export type ExitCodeNumber = (typeof EXIT)[keyof typeof EXIT];

export const EXIT_CODES: ExitCode[] = [
  { code: "0", meaning: "Success" },
  { code: "1", meaning: "General or usage error" },
  { code: "3", meaning: "Server error (5xx)" },
  {
    code: "6",
    meaning: "Resource not found — the requested poster ID or city does not exist",
  },
];

export const ENV_VARS: EnvVar[] = [
  { name: "LP_API_URL", description: "Override API base URL (highest priority)" },
  {
    name: "XDG_CONFIG_HOME",
    description: "Override config directory (default ~/.config)",
  },
];
