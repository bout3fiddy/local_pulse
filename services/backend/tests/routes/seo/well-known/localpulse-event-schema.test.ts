/**
 * Event JSON Schema endpoint — `/.well-known/localpulse/event-schema.json`.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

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

describe("GET /.well-known/localpulse/event-schema.json", () => {
  test("serves application/schema+json with the EventDraftData JSON Schema", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseEventSchemaRoute(app);
    const res = await app.request("/.well-known/localpulse/event-schema.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toBe("application/schema+json");
    const body = (await res.json()) as {
      type?: string;
      properties?: Record<string, unknown>;
      required?: string[];
    };
    expect(body.type).toBe("object");
    expect(body.properties).toBeDefined();
    // Required core fields the audit blocks publish on.
    expect(body.properties).toHaveProperty("title");
    expect(body.properties).toHaveProperty("venue_name");
    expect(body.properties).toHaveProperty("event_datetime_ranges");
  });
});
