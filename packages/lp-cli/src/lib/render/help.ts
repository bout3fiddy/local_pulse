// Heuristic post-process colorizer for `--help` text — kept in sync
// manually with the section labels in `src/docs/help-texts.ts`.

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
