/**
 * Drift-regression guard for the `TIME_INTENTS` registry.
 *
 * The registry in `intents.ts` is the source of truth for every surface's
 * `time_intent` enum. These tests assert:
 *
 *  1. Per-surface tuples (`PUBLIC_TIME_INTENTS`, `CLI_TIME_INTENTS`,
 *     `MCP_TIME_INTENTS`) exactly equal the registry slice computed from
 *     `TIME_INTENTS[].surfaces`.
 *  2. Each surface's Zod enum (`.options`) equals the same tuple.
 *  3. The public surface is a superset of the MCP surface (the MCP
 *     narrowing is encoded via surface metadata, not by a parallel enum).
 *  4. The consumer schemas that embed these enums (REST body/query, CLI
 *     search request, MCP tool args) accept exactly their surface's
 *     intents and reject the others.
 *
 * If a future contributor drops an intent from the registry without
 * updating the derived tuples, tests (1)/(2) fail. If someone widens an
 * enum without touching the registry, tests (3)/(4) fail. Either way the
 * drift is caught at build time rather than in production.
 */
import { describe, expect, it } from "bun:test";

import {
  CLI_TIME_INTENTS,
  CliTimeIntentSchema,
  MCP_TIME_INTENTS,
  McpTimeIntentSchema,
  PUBLIC_TIME_INTENTS,
  PublicTimeIntentSchema,
  TIME_INTENTS,
  type TimeIntentId,
  type TimeIntentSurface,
} from "./intents";
import { SearchEventsRequestSchema, EventsQuerySchema } from "../events/query";
import { CliSearchRequestSchema } from "../cli/search";
import { SearchEventsArgsSchema, SEARCH_TIME_INTENT_VALUES } from "../mcp/tools";

function intentsOn(surface: TimeIntentSurface): TimeIntentId[] {
  return TIME_INTENTS.filter((spec) => spec.surfaces.includes(surface)).map(
    (spec) => spec.id,
  );
}

describe("TIME_INTENTS registry — drift guard", () => {
  it("exposes today|weekend|upcoming on the public surface", () => {
    expect([...PUBLIC_TIME_INTENTS] as TimeIntentId[]).toEqual(
      intentsOn("public"),
    );
    expect([...PUBLIC_TIME_INTENTS] as TimeIntentId[]).toEqual([
      "today",
      "weekend",
      "upcoming",
    ]);
  });

  it("exposes today|weekend|upcoming on the CLI surface", () => {
    expect([...CLI_TIME_INTENTS] as TimeIntentId[]).toEqual(intentsOn("cli"));
    expect([...CLI_TIME_INTENTS] as TimeIntentId[]).toEqual([
      "today",
      "weekend",
      "upcoming",
    ]);
  });

  it("narrows MCP to today|weekend (upcoming withheld by design)", () => {
    expect([...MCP_TIME_INTENTS] as TimeIntentId[]).toEqual(intentsOn("mcp"));
    expect([...MCP_TIME_INTENTS] as TimeIntentId[]).toEqual([
      "today",
      "weekend",
    ]);
  });

  it("PUBLIC ⊇ MCP", () => {
    for (const intent of MCP_TIME_INTENTS) {
      expect(PUBLIC_TIME_INTENTS).toContain(intent);
    }
  });

  it("PUBLIC == CLI (shared superset)", () => {
    expect([...PUBLIC_TIME_INTENTS] as TimeIntentId[]).toEqual([
      ...CLI_TIME_INTENTS,
    ]);
  });
});

describe("Surface Zod enums reflect the registry slice", () => {
  it("PublicTimeIntentSchema.options == PUBLIC_TIME_INTENTS", () => {
    expect([...PublicTimeIntentSchema.options]).toEqual([
      ...PUBLIC_TIME_INTENTS,
    ]);
  });

  it("CliTimeIntentSchema.options == CLI_TIME_INTENTS", () => {
    expect([...CliTimeIntentSchema.options]).toEqual([...CLI_TIME_INTENTS]);
  });

  it("McpTimeIntentSchema.options == MCP_TIME_INTENTS", () => {
    expect([...McpTimeIntentSchema.options]).toEqual([...MCP_TIME_INTENTS]);
  });

  it("SEARCH_TIME_INTENT_VALUES (MCP tools export) equals the registry slice", () => {
    expect([...SEARCH_TIME_INTENT_VALUES] as TimeIntentId[]).toEqual([
      ...MCP_TIME_INTENTS,
    ]);
  });
});

describe("Consumer schemas accept exactly their surface's intents", () => {
  it("EventsQuerySchema (public) accepts all three and rejects unknowns", () => {
    for (const intent of PUBLIC_TIME_INTENTS) {
      expect(
        EventsQuerySchema.safeParse({ time_intent: intent }).success,
      ).toBe(true);
    }
    expect(
      EventsQuerySchema.safeParse({ time_intent: "tomorrow" }).success,
    ).toBe(false);
  });

  it("SearchEventsRequestSchema (public) accepts all three", () => {
    for (const intent of PUBLIC_TIME_INTENTS) {
      expect(
        SearchEventsRequestSchema.safeParse({ query: "jazz", time_intent: intent })
          .success,
      ).toBe(true);
    }
  });

  it("CliSearchRequestSchema accepts all three", () => {
    for (const intent of CLI_TIME_INTENTS) {
      expect(
        CliSearchRequestSchema.safeParse({ query: "jazz", time_intent: intent })
          .success,
      ).toBe(true);
    }
  });

  it("SearchEventsArgsSchema (MCP) rejects `upcoming` (narrowing)", () => {
    expect(
      SearchEventsArgsSchema.safeParse({ query: "jazz", time_intent: "today" })
        .success,
    ).toBe(true);
    expect(
      SearchEventsArgsSchema.safeParse({ query: "jazz", time_intent: "weekend" })
        .success,
    ).toBe(true);
    expect(
      SearchEventsArgsSchema.safeParse({
        query: "jazz",
        time_intent: "upcoming",
      }).success,
    ).toBe(false);
  });
});
