/**
 * Charter endpoint — `/.well-known/localpulse/charter.md`.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { CHARTER_SECTIONS } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseCharterRoute } from "../../../../src/routes/seo/well-known/localpulse/charter";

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

describe("GET /.well-known/localpulse/charter.md", () => {
  test("serves text/markdown with the editorial charter body", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseCharterRoute(app);
    const res = await app.request("/.well-known/localpulse/charter.md");
    expect(res.status).toBe(200);
    const ct = res.headers.get("Content-Type") ?? "";
    expect(ct).toContain("text/markdown");
    expect(ct).toContain("variant=GFM");
    const body = await res.text();
    expect(body).toContain("Local Pulse draft quality charter");
    // Every CHARTER_SECTIONS heading must be present.
    for (const section of CHARTER_SECTIONS) {
      expect(body).toContain(`## ${section.label}`);
    }
  });
});
