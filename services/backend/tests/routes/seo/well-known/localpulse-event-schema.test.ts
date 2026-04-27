/**
 * Event JSON Schema endpoint — `/.well-known/localpulse/event-schema.json`.
 *
 * The route serves the **CLI input** shape (nested `description: {intro,
 * lineup_focus, experience_focus}`), not the wire shape, so it stays in
 * lock-step with `/.well-known/localpulse/event-example.json`. Fields
 * present only on the wire side (`description_paragraphs`) are filtered
 * from the audit-required iteration.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { AUDIT_REQUIRED_FIELDS } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseEventSchemaRoute } from "../../../../src/routes/seo/well-known/localpulse/event-schema";

// Wire-only fields that the CLI input schema does NOT expose; the audit
// gates them after `mapInputToWire` flattens `description.{intro,
// lineup_focus, experience_focus}` into `description: string` +
// `description_paragraphs: string[]`.
const WIRE_ONLY_AUDIT_FIELDS = new Set(["description_paragraphs"]);

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

type EventSchemaBody = {
  type?: string;
  properties?: Record<string, Record<string, unknown>>;
  required?: string[];
  "x-localpulse-audit"?: {
    description?: string;
    required?: string[];
    one_of?: string[][];
    audit_url?: string;
    charter_url?: string;
  };
};

async function fetchSchema(): Promise<EventSchemaBody> {
  const app = new Hono<AppEnv>();
  registerLocalpulseEventSchemaRoute(app);
  const res = await app.request("/.well-known/localpulse/event-schema.json");
  expect(res.status).toBe(200);
  expect(res.headers.get("Content-Type")).toBe("application/schema+json");
  return (await res.json()) as EventSchemaBody;
}

describe("GET /.well-known/localpulse/event-schema.json", () => {
  test("serves application/schema+json with the CLI input JSON Schema (nested description)", async () => {
    const body = await fetchSchema();
    expect(body.type).toBe("object");
    expect(body.properties).toBeDefined();
    expect(body.properties).toHaveProperty("title");
    expect(body.properties).toHaveProperty("venue_name");
    expect(body.properties).toHaveProperty("event_datetime_ranges");
    // Input shape exposes nested `description`, NOT flat
    // `description_paragraphs` (that's wire-only, post-flatten).
    expect(body.properties).toHaveProperty("description");
    expect(body.properties).not.toHaveProperty("description_paragraphs");
    const descSchema = body.properties!.description;
    expect((descSchema as Record<string, unknown>).type).toBe("object");
  });

  test("every input-shape property named in AUDIT_REQUIRED_FIELDS carries x-localpulse-audit-required", async () => {
    const body = await fetchSchema();
    expect(body.properties).toBeDefined();
    for (const entry of AUDIT_REQUIRED_FIELDS) {
      if (WIRE_ONLY_AUDIT_FIELDS.has(entry.field)) continue;
      const prop = body.properties![entry.field];
      expect(prop).toBeDefined();
      const marker = prop!["x-localpulse-audit-required"];
      if (entry.one_of) {
        expect(marker).toBe(entry.one_of.join("|"));
      } else {
        expect(marker).toBe(true);
      }
    }
  });

  test("x-localpulse-audit top-level summary exposes required + one_of groups + absolute URLs", async () => {
    const body = await fetchSchema();
    const summary = body["x-localpulse-audit"];
    expect(summary).toBeDefined();
    expect(summary!.description).toContain("Editorial audit");
    // Wire-only audit fields (e.g. `description_paragraphs`, which the
    // CLI flattens into `description.{lineup_focus, experience_focus}`)
    // are filtered from the summary so it stays consistent with the
    // input-shape `properties`. An agent that walks `summary.required`
    // and tries to set every field will not find a key the served
    // schema rejects.
    const alwaysRequired = AUDIT_REQUIRED_FIELDS.filter(
      (f) => !f.one_of && !WIRE_ONLY_AUDIT_FIELDS.has(f.field),
    ).map((f) => f.field);
    expect(summary!.required).toEqual(alwaysRequired);
    expect(summary!.required).not.toContain("description_paragraphs");
    // WP-05: `description` and `description_paragraphs` were promoted out
    // of the legacy `oneOf` group — both are now always-required.
    // `[performers, entities]` is the only surviving group (music-gated).
    expect(summary!.one_of).toEqual([["performers", "entities"]]);
    expect(summary!.audit_url).toBe(
      "https://localpulse.nl/.well-known/localpulse/audit-checks.json",
    );
    expect(summary!.charter_url).toBe(
      "https://localpulse.nl/.well-known/localpulse/charter.md",
    );
  });

  test("annotation URLs track the configured siteUrl (regression guard)", async () => {
    for (const siteUrl of [
      "https://localpulse.nl",
      "https://staging.example.test",
    ]) {
      setEnv({ SITE_URL: siteUrl });
      const body = await fetchSchema();
      const summary = body["x-localpulse-audit"];
      expect(summary!.audit_url?.startsWith(siteUrl)).toBe(true);
      expect(summary!.charter_url?.startsWith(siteUrl)).toBe(true);
    }
  });

  test("structural required: title, venue_name, and the nested description block", async () => {
    // The input schema's three description slots all carry `min(1)`,
    // so the parent `description` object is non-optional and lands in
    // the structural required set alongside title + venue_name.
    const body = await fetchSchema();
    expect(body.required).toEqual(["title", "venue_name", "description"]);
  });

  test("served-schema property keys match `EventInputObjectSchema.shape` (well-known surfaces are in lock-step)", async () => {
    // Codex PR #146 review: regression guard. Previously the example
    // emitted nested-input shape while the schema was wire shape, so
    // an agent following the publish-skill flow ("fetch schema, copy
    // example, lint") would fail with `schema_invalid`. Assert the
    // schema endpoint and the example endpoint share the same
    // structural source-of-truth.
    const { EventInputObjectSchema } = await import("@localpulse/api-contracts");
    const { buildEventExample } = await import("@localpulse/api-contracts/docs");
    const body = await fetchSchema();
    expect(Object.keys(body.properties ?? {}).sort()).toEqual(
      Object.keys(EventInputObjectSchema.shape).sort(),
    );
    const exampleParse = EventInputObjectSchema.safeParse(buildEventExample());
    expect(exampleParse.success).toBe(true);
  });
});
