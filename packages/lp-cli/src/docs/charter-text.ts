/**
 * Re-export shim — the Bun text-loaded charter markdown (`CHARTER_MD`) and
 * its `extractCharterSection` convenience helper live in
 * `@localpulse/api-contracts/docs/charter-text`. Importing through the
 * subpath keeps the Bun-only `with { type: "text" }` syntax confined to one
 * file inside api-contracts (the SPA's Vite build never touches it).
 */
export {
  CHARTER_MD,
  CHARTER_HEADINGS_PARSED,
  CHARTER_SECTIONS,
  extractCharterSection,
} from "@localpulse/api-contracts/docs/charter-text";
