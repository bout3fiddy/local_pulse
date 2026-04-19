/**
 * Wire-contract pin for the agent-skill bodies. Audits 1-3 of `/.well-known/
 * agent-skills/<slug>/SKILL.md` flagged drift between prose and the actual
 * MCP/CLI contracts; this test makes that drift fail the build instead of
 * shipping cached for an hour.
 *
 * What we pin:
 *   - SEARCH body uses the dotted MCP tool name `localpulse.search.events`.
 *   - SEARCH body lists `time_intent: today | weekend` and **never**
 *     mentions the historical wrong values (`this_weekend`, `date_range`).
 *   - SEARCH body uses the real response field names (`results`,
 *     `event_datetime`, `next_cursor`, `frontend_url`) and **never** the
 *     historical wrong names (`events`, `starts_at`, `venue`).
 *   - SEARCH body lists the real numeric limit ceiling (25, not 50) and
 *     describes `cursor` as a number.
 *   - PUBLISH body advertises only the real exit codes 0/1/2/3 — never the
 *     fabricated 10/20/30/40.
 *   - PUBLISH body links to every machine-readable agent surface it should
 *     hand out, and embeds the real EMBED_PLATFORMS allowlist.
 */

import { describe, expect, test } from "bun:test";

import { EMBED_PLATFORMS } from "@localpulse/api-contracts";
import { EXIT_CODES } from "@localpulse/api-contracts/docs";

import { TOOL_SEARCH_EVENTS } from "../../../../src/services/mcp/tools/index";
import { buildSkillBodies } from "../../../../src/routes/seo/well-known/skill-content";

const SITE = "https://localpulse.nl";

describe("SEARCH skill body", () => {
  const search = buildSkillBodies(SITE).search;

  test("uses the dotted wire-contract tool name", () => {
    expect(TOOL_SEARCH_EVENTS).toBe("localpulse.search.events");
    expect(search).toContain(TOOL_SEARCH_EVENTS);
  });

  test("documents the correct time_intent enum values", () => {
    expect(search).toMatch(/`today`/);
    expect(search).toMatch(/`weekend`/);
    expect(search).not.toMatch(/this_weekend/);
    expect(search).not.toMatch(/date_range/);
  });

  test("documents the real response shape (results / event_datetime / frontend_url)", () => {
    expect(search).toContain('"results"');
    expect(search).toContain('"event_datetime"');
    expect(search).toContain('"next_cursor"');
    expect(search).toContain('"frontend_url"');
    // The historical wrong names from the audit must not reappear.
    expect(search).not.toContain('"events"');
    expect(search).not.toContain('"starts_at"');
    expect(search).not.toMatch(/^\| `venue` \|/m);
    expect(search).not.toMatch(/^\| `url` \|/m);
  });

  test("documents the correct numeric limits + numeric cursor", () => {
    expect(search).toContain("1–25");
    expect(search).not.toContain("1–50");
    // The cursor row in the input table calls out `number`, not `string`.
    expect(search).toMatch(/\| `cursor` \| number \|/);
  });

  test("includes the MCP transport handshake instructions", () => {
    expect(search).toContain("initialize");
    expect(search).toContain("Mcp-Session-Id");
    expect(search).toContain("Accept: application/json, text/event-stream");
    expect(search).toContain("No auth required");
  });
});

describe("PUBLISH skill body", () => {
  const publish = buildSkillBodies(SITE).publish;

  test("advertises only the real exit codes (0/1/2/3) — never 10/20/30/40", () => {
    for (const c of EXIT_CODES) {
      expect(publish).toContain(`\`${c.code}\` ${c.meaning}`);
    }
    for (const fake of ["10", "20", "30", "40"]) {
      // The fabricated codes must not appear as "- `NN` ..." entries.
      expect(publish).not.toMatch(new RegExp(`^- \`${fake}\``, "m"));
    }
  });

  test("links to every machine-readable agent surface", () => {
    expect(publish).toContain("/.well-known/localpulse/event-schema.json");
    expect(publish).toContain("/.well-known/localpulse/event-example.json");
    expect(publish).toContain("/.well-known/localpulse/audit-checks.json");
    expect(publish).toContain("/.well-known/localpulse/charter.md");
    expect(publish).toContain("/.well-known/localpulse/index.json");
  });

  test("embeds the real EMBED_PLATFORMS allowlist", () => {
    for (const platform of EMBED_PLATFORMS) {
      expect(publish).toContain(`\`${platform}\``);
    }
  });

  test("documents the agent-friendly auth and JSON paths", () => {
    expect(publish).toContain("LP_TOKEN");
    expect(publish).toContain("--token");
    expect(publish).toContain("--json");
    expect(publish).toContain("publish - poster.jpg"); // stdin form
  });

  test("calls out the human-only token-mint reality", () => {
    expect(publish).toContain("https://localpulse.nl/dev");
    expect(publish.toLowerCase()).toContain("client-rendered");
    expect(publish.toLowerCase()).toContain("no programmatic provisioning");
  });
});

describe("OVERVIEW skill body", () => {
  const overview = buildSkillBodies(SITE).overview;

  test("points at the manifest as the single-fetch entry point", () => {
    expect(overview).toContain("/.well-known/localpulse/index.json");
    expect(overview).toContain('rel="agent-manifest"');
  });

  test("points at both task-specific skills", () => {
    expect(overview).toContain("/.well-known/agent-skills/search-events/SKILL.md");
    expect(overview).toContain("/.well-known/agent-skills/publish-draft/SKILL.md");
  });
});
