import type { EnvVar, ExitCode, Flag } from "./types";

export const GLOBAL_FLAGS: Flag[] = [
  { name: "--help", description: "Show help" },
  { name: "--version", description: "Show version" },
  { name: "--json", description: "Output structured JSON (supported by all commands)" },
];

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
];

export const ENV_VARS: EnvVar[] = [
  { name: "LP_TOKEN", description: "Override stored auth token" },
  { name: "LP_API_URL", description: "Override API base URL (highest priority)" },
  {
    name: "XDG_CONFIG_HOME",
    description: "Override config directory (default ~/.config)",
  },
];
