// Heuristic colorization for `--help` text.
//
// The CLI's help corpus (`src/docs/help-texts.ts`) is hand-authored as
// flat strings, not structured data, so we apply ANSI as a post-process
// using line-anchored matches against known idioms:
//
//   - Section headers (`Commands:`, `Options:`, `Examples:`, …) at
//     line start, terminated by `:` — bold yellow via `styles.section`.
//   - The `Usage: ` prefix on the first line — same treatment.
//   - Backtick-quoted spans `\`like-this\`` — `styles.code` (cyan).
//
// Everything else passes through verbatim. When called with monochrome
// styles (test env, --json/--quiet, non-TTY), this is the identity
// function and the existing render-help snapshot tests stay byte-locked.

import type { Styles } from "./styles";

const KNOWN_SECTIONS = [
  "Arguments",
  "Behavior",
  "Commands",
  "Environment",
  "Event fields",
  "Examples",
  "Exit codes",
  "Flow",
  "Idempotency",
  "Iteration loop",
  "Key routing",
  "Local dev",
  "Options",
  "Quick start",
  "Subcommands",
  "Two modes",
  "Two pairing paths",
  "Update event fields",
  "View current fields",
];

const SECTION_HEADER_RE = new RegExp(`^(?:${KNOWN_SECTIONS.join("|")}):$`, "gm");
const USAGE_PREFIX_RE = /^(Usage: )/gm;
const BACKTICK_SPAN_RE = /`([^`\n]+)`/g;

export function colorizeHelp(text: string, styles: Styles): string {
  let out = text;
  out = out.replace(SECTION_HEADER_RE, (m) => styles.section(m));
  out = out.replace(USAGE_PREFIX_RE, (_, prefix) => styles.section(prefix));
  out = out.replace(BACKTICK_SPAN_RE, (_, inner) => `\`${styles.code(inner)}\``);
  return out;
}
