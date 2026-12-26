/**
 * Drift-regression guard for the `TIME_INTENTS` registry.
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
import { EventsQuerySchema } from "../events/query";
import {
  EventsListArgsSchema,
  EVENTS_LIST_TIME_INTENT_VALUES,
} from "../mcp/tools";

function intentsOn(surface: TimeIntentSurface): TimeIntentId[] {
  return TIME_INTENTS.filter((spec) => spec.surfaces.includes(surface)).map(
    (spec) => spec.id,
  );
}

describe("TIME_INTENTS registry — drift guard", () => {
  it("exposes today|weekend|upcoming on public, CLI, and MCP surfaces", () => {
    expect([...PUBLIC_TIME_INTENTS] as TimeIntentId[]).toEqual(
      intentsOn("public"),
    );
    expect([...CLI_TIME_INTENTS] as TimeIntentId[]).toEqual(intentsOn("cli"));
    expect([...MCP_TIME_INTENTS] as TimeIntentId[]).toEqual(intentsOn("mcp"));
    expect([...MCP_TIME_INTENTS] as TimeIntentId[]).toEqual([
      "today",
      "weekend",
      "upcoming",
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

  it("EVENTS_LIST_TIME_INTENT_VALUES equals MCP_TIME_INTENTS", () => {
    expect([...EVENTS_LIST_TIME_INTENT_VALUES] as TimeIntentId[]).toEqual([
      ...MCP_TIME_INTENTS,
    ]);
  });
});

describe("Consumer schemas accept their surface's intents", () => {
  it("EventsQuerySchema accepts all three and rejects unknowns", () => {
    for (const intent of PUBLIC_TIME_INTENTS) {
      expect(
        EventsQuerySchema.safeParse({ time_intent: intent }).success,
      ).toBe(true);
    }
    expect(
      EventsQuerySchema.safeParse({ time_intent: "tomorrow" }).success,
    ).toBe(false);
  });

  it("EventsListArgsSchema (MCP) accepts today, weekend, upcoming", () => {
    for (const intent of MCP_TIME_INTENTS) {
      expect(
        EventsListArgsSchema.safeParse({ time_intent: intent }).success,
      ).toBe(true);
    }
    expect(
      EventsListArgsSchema.safeParse({ time_intent: "tomorrow" }).success,
    ).toBe(false);
  });
});
