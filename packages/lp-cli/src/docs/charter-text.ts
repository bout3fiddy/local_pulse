import charterMarkdown from "../guides/draft-quality.md" with { type: "text" };

import {
  CHARTER_SECTIONS,
  extractCharterSectionFrom,
  parseCharterHeadings,
} from "./charter";

/**
 * Bun-side loader for the editorial charter. Imports the markdown via
 * `with { type: "text" }` (Bun-only), then re-exports the convenience
 * helpers bound to the raw text so CLI commands don't have to pass it
 * explicitly on every call.
 *
 * The frontend owns its own loader via `?raw` in Vite — it does not
 * import from this file.
 */

export const CHARTER_MD: string = charterMarkdown;

export const CHARTER_HEADINGS_PARSED = parseCharterHeadings(charterMarkdown);

export function extractCharterSection(name: string): string | null {
  return extractCharterSectionFrom(charterMarkdown, name);
}

export { CHARTER_SECTIONS };
