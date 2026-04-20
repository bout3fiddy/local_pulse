/**
 * @localpulse/api-contracts/docs — cross-runtime documentation primitives.
 *
 * Pure data + types describing the CLI's surface and the editorial charter,
 * shared between the CLI (which renders them in `--help` and `drafts guide`),
 * the public-runtime devdocs page, and the backend's
 * `/.well-known/localpulse/*` agent-discovery endpoints.
 *
 * Charter loading is split: `./charter` exports the section list and pure
 * helpers; `./charter-text` exports `CHARTER_MD` via Bun's text import. Vite
 * consumers should import `@localpulse/api-contracts/docs/draft-quality.md?raw`
 * instead of `./charter-text` so they don't pay the Bun-only syntax cost.
 */

export * from "./types";
export * from "./audit";
export * from "./audit-required-fields";
export * from "./flags";
export * from "./schema";
export * from "./charter";
export { buildEventExample } from "./event-example";

// `charter-text` (the Bun text loader for `draft-quality.md`) is intentionally
// NOT re-exported here. Bun consumers (CLI, backend) should import directly:
//   import { CHARTER_MD } from "@localpulse/api-contracts/docs/charter-text";
// Vite consumers (SPA) should use the markdown subpath instead:
//   import md from "@localpulse/api-contracts/docs/draft-quality.md?raw";
// Keeping the Bun-only `with { type: "text" }` syntax out of the barrel
// prevents the SPA's tsconfig from transitively type-checking it.
