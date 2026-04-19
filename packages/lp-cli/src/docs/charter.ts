/**
 * Re-export shim — charter section list and pure helpers live in
 * `@localpulse/api-contracts/docs`. The raw markdown lives in
 * `libs/api-contracts/src/docs/draft-quality.md` and is loaded via the
 * `./charter-text` Bun loader (or `?raw` for Vite).
 */
export {
  CHARTER_SECTIONS,
  extractCharterSectionFrom,
  parseCharterHeadings,
} from "@localpulse/api-contracts/docs";
