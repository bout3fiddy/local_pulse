/**
 * Audit-checks endpoint — `/.well-known/localpulse/audit-checks.json`.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { AUDIT_CHECKS } from "@localpulse/api-contracts/docs";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseAuditChecksRoute } from "../../../../src/routes/seo/well-known/localpulse/audit-checks";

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

describe("GET /.well-known/localpulse/audit-checks.json", () => {
  test("serves JSON with the AUDIT_CHECKS array and surrounding prose", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseAuditChecksRoute(app);
    const res = await app.request("/.well-known/localpulse/audit-checks.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = (await res.json()) as {
      description?: string;
      json_note?: string;
      checks?: Array<{ section: string; required: string; checks: string }>;
      quality_tips?: string[];
      media_types?: string[];
    };
    expect(body.checks).toEqual(AUDIT_CHECKS);
    expect(body.description?.length ?? 0).toBeGreaterThan(0);
    expect(body.json_note?.length ?? 0).toBeGreaterThan(0);
    expect(body.quality_tips?.length ?? 0).toBeGreaterThan(0);
    expect(body.media_types?.length ?? 0).toBeGreaterThan(0);
  });
});
