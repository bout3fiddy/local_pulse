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

import {
  EMBED_PLATFORMS,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  SearchEventsArgsSchema,
} from "@localpulse/api-contracts";
import { EXIT_CODES } from "@localpulse/api-contracts/docs";

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
} from "@localpulse/api-contracts";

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
    expect(search).toContain("Accept: application/json, text/event-stream");
    expect(search).toContain("No auth required");
  });

  test("does not instruct clients to replay Mcp-Session-Id (the endpoint is stateless)", () => {
    // Regression: the published skill previously told agents to replay
    // `Mcp-Session-Id` from the `initialize` response, but `/mcp` never
    // sets that header, so strict clients would treat the missing header
    // as a protocol failure.
    expect(search).not.toMatch(/replay.*Mcp-Session-Id/i);
  });

  test("calls out the read/write datetime-shape asymmetry with a pointer to the write form", () => {
    // Regression: an external agent round-tripping a search result needs
    // to know the read shape (`event_datetime` / `event_datetimes` flat)
    // is not the write shape (`event_datetime_ranges: [{start, stop?}]`).
    expect(search).toMatch(/Datetime shape/i);
    expect(search).toContain("event_datetime_ranges");
    expect(search).toContain("{start, stop?}");
    expect(search).toContain("/.well-known/localpulse/event-schema.json");
    // Must not claim the shapes are the same.
    expect(search).not.toMatch(/read.*write.*same/i);
  });

  test("pins limits + enum to the SearchEventsArgsSchema source of truth", () => {
    // Probe boundaries to pin the schema — if `SEARCH_LIMIT`/`SEARCH_CURSOR`/
    // `SEARCH_TIME_INTENT_VALUES` drift, these parses change behavior and
    // the test fails. The skill body interpolates the same constants, so
    // prose and schema cannot drift apart.
    expect(SEARCH_TIME_INTENT_VALUES.length).toBeGreaterThan(0);
    for (const intent of SEARCH_TIME_INTENT_VALUES) {
      expect(
        SearchEventsArgsSchema.safeParse({ time_intent: intent }).success,
      ).toBe(true);
      expect(search).toMatch(new RegExp(`\`${intent}\``));
    }
    expect(
      SearchEventsArgsSchema.safeParse({ time_intent: "this_weekend" }).success,
    ).toBe(false);

    const defaults = SearchEventsArgsSchema.parse({});
    expect(defaults.limit).toBe(SEARCH_LIMIT.DEFAULT);
    expect(defaults.cursor).toBe(SEARCH_CURSOR.DEFAULT);
    expect(
      SearchEventsArgsSchema.safeParse({ limit: SEARCH_LIMIT.MIN }).success,
    ).toBe(true);
    expect(
      SearchEventsArgsSchema.safeParse({ limit: SEARCH_LIMIT.MAX }).success,
    ).toBe(true);
    expect(
      SearchEventsArgsSchema.safeParse({ limit: SEARCH_LIMIT.MIN - 1 }).success,
    ).toBe(false);
    expect(
      SearchEventsArgsSchema.safeParse({ limit: SEARCH_LIMIT.MAX + 1 }).success,
    ).toBe(false);
    expect(
      SearchEventsArgsSchema.safeParse({ cursor: SEARCH_CURSOR.MAX }).success,
    ).toBe(true);
    expect(
      SearchEventsArgsSchema.safeParse({ cursor: SEARCH_CURSOR.MAX + 1 }).success,
    ).toBe(false);

    expect(search).toContain(
      `${SEARCH_LIMIT.MIN}–${SEARCH_LIMIT.MAX}`,
    );
    expect(search).toContain(`default ${SEARCH_LIMIT.DEFAULT}`);
    expect(search).toContain(
      `${SEARCH_CURSOR.MIN}–${SEARCH_CURSOR.MAX}`,
    );
  });

  test("documents findings with the `field` key the CLI actually emits", () => {
    // The CLI's `audit.findings` entries (AuditFinding in
    // packages/lp-cli/src/lib/event-draft-audit.ts) are shaped
    // `{field, message, action}` — agents that parse `path` silently
    // fail. Keep the documented key in lock-step.
    const publish = buildSkillBodies(SITE).publish;
    expect(publish).toContain("{field, message, action}");
    expect(publish).not.toContain("{path, message, action}");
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

  test("calls out the human-step UX (browser-rendered token-mint UI)", () => {
    expect(publish).toContain("https://localpulse.nl/dev");
    expect(publish.toLowerCase()).toContain("client-rendered");
  });

  test("advertises the RFC 8628 device-code path as the agent-friendly default", () => {
    expect(publish).toContain("localpulse auth login --device");
    expect(publish).toContain(DEVICE_CODE.RFC8628_GRANT_TYPE);
    // Pinned via constants — drift in DEVICE_CODE_PATHS fails this assertion.
    expect(publish).toContain(`https://localpulse.nl${DEVICE_CODE_PATHS.CODE}`);
    expect(publish).toContain(`https://localpulse.nl${DEVICE_CODE_PATHS.TOKEN}`);
  });

  test("datetime description matches the strict writer contract (WP-04)", () => {
    // The skill body must tell agents the actual writer rule:
    // offset-bearing ISO-8601 only, `Z` and naive rejected. The old
    // "offset optional, treated as UTC if absent" wording was directly
    // contradicted by `DateTimeAmsterdam` — agents following the doc
    // produced payloads that the writer then rejected.
    expect(publish).toContain("ISO 8601 with explicit offset");
    expect(publish).toContain("`Z` and naive");
    expect(publish).toContain("rejected");
    expect(publish).not.toContain("offset optional");
    expect(publish).not.toContain("treated as UTC if absent");
  });
});

describe("OVERVIEW skill body", () => {
  const overview = buildSkillBodies(SITE).overview;

  test("mentions the device-code flag for first-pairing", () => {
    expect(overview).toContain("--device");
  });


  test("points at the manifest as the single-fetch entry point", () => {
    expect(overview).toContain("/.well-known/localpulse/index.json");
    expect(overview).toContain('rel="agent-manifest"');
  });

  test("points at both task-specific skills", () => {
    expect(overview).toContain("/.well-known/agent-skills/search-events/SKILL.md");
    expect(overview).toContain("/.well-known/agent-skills/publish-draft/SKILL.md");
  });
});
