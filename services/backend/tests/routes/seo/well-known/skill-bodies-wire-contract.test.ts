import { describe, expect, test } from "bun:test";

import {
  EVENTS_LIST_LIMIT,
  EVENTS_LIST_TIME_INTENT_VALUES,
  EventsListArgsSchema,
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
} from "@localpulse/api-contracts";
import { EXIT_CODES } from "@localpulse/api-contracts/docs";

import { buildSkillBodies } from "../../../../src/routes/seo/well-known/skill-content";

const SITE = "https://localpulse.nl";

describe("BROWSE skill body", () => {
  const browse = buildSkillBodies(SITE).browse;

  test("advertises the three read-only MCP tool names and drops search", () => {
    expect(browse).toContain(TOOL_CITIES_LIST);
    expect(browse).toContain(TOOL_EVENTS_LIST);
    expect(browse).toContain(TOOL_EVENT_DETAIL);
    expect(browse).not.toContain("localpulse.search.events");
  });

  test("documents time_intent values, limit 1-1000, and unbounded offset", () => {
    for (const intent of EVENTS_LIST_TIME_INTENT_VALUES) {
      expect(
        EventsListArgsSchema.safeParse({ time_intent: intent }).success,
      ).toBe(true);
      expect(browse).toContain(`\`${intent}\``);
    }
    expect(browse).toContain(`${EVENTS_LIST_LIMIT.MIN}–${EVENTS_LIST_LIMIT.MAX}`);
    expect(browse).toContain("`offset`");
    expect(browse).toContain('"next_offset"');
  });

  test("documents direct JSON/ICS catalog feeds", () => {
    expect(browse).toContain("/catalog.json");
    expect(browse).toContain("/{city}.json");
    expect(browse).toContain("/{city}.ics");
  });
});

describe("OVERVIEW skill body", () => {
  const overview = buildSkillBodies(SITE).overview;

  test("documents read-only CLI commands, exit codes, and no auth/publish surface", () => {
    expect(overview).toContain("localpulse cities");
    expect(overview).toContain("localpulse events list");
    expect(overview).toContain("localpulse events show");
    expect(overview).not.toContain("LP_TOKEN");
    expect(overview).not.toContain("auth login");
    for (const entry of EXIT_CODES) {
      expect(overview).toContain(`\`${entry.code}\``);
    }
  });
});
