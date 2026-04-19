import charterMarkdown from "./draft-quality.md" with { type: "text" };

import {
  CHARTER_SECTIONS,
  extractCharterSectionFrom,
  parseCharterHeadings,
} from "./charter";

/**
 * Bun-side loader for the editorial charter. CLI and backend both import the
 * raw markdown via `with { type: "text" }` (Bun-only). Vite consumers import
 * `./draft-quality.md?raw` directly via the `@localpulse/api-contracts`
 * package subpath instead.
 *
 * Each `bun build` (release or backend) inlines the markdown into the
 * resulting bundle — the release-test asserts the bundle still contains the
 * "Local Pulse draft quality charter" heading.
 */

export const CHARTER_MD: string = charterMarkdown;

export const CHARTER_HEADINGS_PARSED = parseCharterHeadings(charterMarkdown);

export function extractCharterSection(name: string): string | null {
  return extractCharterSectionFrom(charterMarkdown, name);
}

export { CHARTER_SECTIONS };
