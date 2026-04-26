/**
 * Event JSON Schema endpoint — `/.well-known/localpulse/event-schema.json`.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { AUDIT_REQUIRED_FIELDS } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseEventSchemaRoute } from "../../../../src/routes/seo/well-known/localpulse/event-schema";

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
  test("serves application/schema+json with the EventDraftData JSON Schema", async () => {
    const body = await fetchSchema();
    expect(body.type).toBe("object");
    expect(body.properties).toBeDefined();
    expect(body.properties).toHaveProperty("title");
    expect(body.properties).toHaveProperty("venue_name");
    expect(body.properties).toHaveProperty("event_datetime_ranges");
  });

  test("every property named in AUDIT_REQUIRED_FIELDS carries x-localpulse-audit-required", async () => {
    const body = await fetchSchema();
    expect(body.properties).toBeDefined();
    for (const entry of AUDIT_REQUIRED_FIELDS) {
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
    // Always-required fields = AUDIT_REQUIRED_FIELDS entries without one_of.
    const alwaysRequired = AUDIT_REQUIRED_FIELDS.filter((f) => !f.one_of).map(
      (f) => f.field,
    );
    expect(summary!.required).toEqual(alwaysRequired);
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

  test("structural required stays narrow — schema still only requires title + venue_name", async () => {
    const body = await fetchSchema();
    expect(body.required).toEqual(["title", "venue_name"]);
  });
});
