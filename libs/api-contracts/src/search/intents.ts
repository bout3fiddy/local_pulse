/**
 * Single source of truth for every `time_intent` enum across MCP, REST, CLI,
 * and the frontend. The four surfaces do NOT agree — MCP intentionally
 * narrows — so the registry encodes per-surface membership as metadata
 * rather than forcing a single enum.
 *
 * Surfaces
 * --------
 *
 *   public   → REST (`GET /api/events`, `POST /api/events/search`) and the
 *              SPA's landing search. Full set: `today | weekend | upcoming`.
 *   cli      → `GET /api/cli/events/search` and the `localpulse search`
 *              command. Superset (same as `public`).
 *   mcp      → `localpulse.search.events` MCP tool. Narrower: the MCP surface
 *              is tightly audited and `upcoming` is withheld until a product
 *              decision broadens it (see DECISIONS.md drift #4).
 *
 * Consumers derive a Zod enum via `timeIntentEnum(surface)` or by pulling the
 * corresponding const tuple (`PUBLIC_TIME_INTENTS`, `CLI_TIME_INTENTS`,
 * `MCP_TIME_INTENTS`). Every surface-scoped enum exported by this module
 * MUST match the registry slice — the drift test in
 * `intents.test.ts` asserts that invariant.
 */
import { z } from "zod";

/** The full set of time intents that exist anywhere in the system. */
export const TIME_INTENT_IDS = ["today", "weekend", "upcoming"] as const;
export type TimeIntentId = (typeof TIME_INTENT_IDS)[number];

/** Which wire surfaces a given intent is exposed on. */
export type TimeIntentSurface = "public" | "cli" | "mcp";

export interface TimeIntentSpec {
  readonly id: TimeIntentId;
  readonly surfaces: readonly TimeIntentSurface[];
  /** Short human-readable note — where this intent is and isn't exposed. */
  readonly notes: string;
}

/**
 * Registry of every time intent. `surfaces` is the *only* source that drives
 * per-surface enum membership; changing the surface list for an entry shifts
 * every derived enum and schema at once.
 */
export const TIME_INTENTS: readonly TimeIntentSpec[] = [
  {
    id: "today",
    surfaces: ["public", "cli", "mcp"],
    notes: "Events starting today in the caller-supplied timezone.",
  },
  {
    id: "weekend",
    surfaces: ["public", "cli", "mcp"],
    notes: "Events between Fri 16:00 and Sun 23:59 local time.",
  },
  {
    id: "upcoming",
    surfaces: ["public", "cli"],
    notes:
      "All future events, effectively no time filter. Withheld from MCP by design (DECISIONS.md drift #4).",
  },
] as const;

// ----- Surface-scoped tuples ----------------------------------------------
//
// Declared as `as const satisfies readonly TimeIntentId[]` so the literal
// types survive (needed by `z.enum(...)`) but renaming an id in
// `TIME_INTENT_IDS` fails typecheck here. The runtime equality with
// `TIME_INTENTS[i].surfaces` is enforced by the drift test in
// `intents.test.ts`.

export const PUBLIC_TIME_INTENTS = [
  "today",
  "weekend",
  "upcoming",
] as const satisfies readonly TimeIntentId[];
export const CLI_TIME_INTENTS = [
  "today",
  "weekend",
  "upcoming",
] as const satisfies readonly TimeIntentId[];
export const MCP_TIME_INTENTS = [
  "today",
  "weekend",
] as const satisfies readonly TimeIntentId[];

export type PublicTimeIntent = (typeof PUBLIC_TIME_INTENTS)[number];
export type CliTimeIntent = (typeof CLI_TIME_INTENTS)[number];
export type McpTimeIntent = (typeof MCP_TIME_INTENTS)[number];

/** Zod enum for a given surface. */
export const PublicTimeIntentSchema = z.enum(PUBLIC_TIME_INTENTS);
export const CliTimeIntentSchema = z.enum(CLI_TIME_INTENTS);
export const McpTimeIntentSchema = z.enum(MCP_TIME_INTENTS);
