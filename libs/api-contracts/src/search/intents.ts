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

function intentsFor(surface: TimeIntentSurface): readonly TimeIntentId[] {
  return TIME_INTENTS.filter((spec) => spec.surfaces.includes(surface)).map(
    (spec) => spec.id,
  );
}

// ----- Surface-scoped tuples ----------------------------------------------
//
// Each tuple is a narrowed const literal — callers that want a Zod enum pass
// it to `z.enum(...)`, or use the surface-scoped `*TimeIntentSchema` below.

export const PUBLIC_TIME_INTENTS = intentsFor("public") as readonly [
  "today",
  "weekend",
  "upcoming",
];
export const CLI_TIME_INTENTS = intentsFor("cli") as readonly [
  "today",
  "weekend",
  "upcoming",
];
export const MCP_TIME_INTENTS = intentsFor("mcp") as readonly [
  "today",
  "weekend",
];

export type PublicTimeIntent = (typeof PUBLIC_TIME_INTENTS)[number];
export type CliTimeIntent = (typeof CLI_TIME_INTENTS)[number];
export type McpTimeIntent = (typeof MCP_TIME_INTENTS)[number];

/** Zod enum for a given surface. */
export const PublicTimeIntentSchema = z.enum(PUBLIC_TIME_INTENTS);
export const CliTimeIntentSchema = z.enum(CLI_TIME_INTENTS);
export const McpTimeIntentSchema = z.enum(MCP_TIME_INTENTS);
