import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import {
  EventDraftDataSchema,
  EventInputObjectSchema,
} from "@localpulse/api-contracts";
import { buildEventExample } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseEventExampleRoute } from "../../../../src/routes/seo/well-known/localpulse/event-example";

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

describe("GET /.well-known/localpulse/event-example.json", () => {
  test("served example parses against EventInputObjectSchema and flattens to EventDraftDataSchema", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseEventExampleRoute(app);
    const res = await app.request("/.well-known/localpulse/event-example.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = await res.json();
    const input = EventInputObjectSchema.parse(body);
    const { intro, lineup_focus, experience_focus } = input.description;
    const wire = {
      ...input,
      description: intro.trim(),
      description_paragraphs: [intro, lineup_focus, experience_focus].map((s) => s.trim()),
    };
    expect(EventDraftDataSchema.safeParse(wire).success).toBe(true);
  });

  test("datetime range is generated relative to now", () => {
    const farFuture = new Date("2099-03-14T12:00:00Z");
    const example = buildEventExample(farFuture);
    for (const range of example.event_datetime_ranges) {
      expect(new Date(range.start).getTime()).toBeGreaterThan(farFuture.getTime());
      expect(new Date(range.stop).getTime()).toBeGreaterThan(
        new Date(range.start).getTime(),
      );
    }
  });
});
