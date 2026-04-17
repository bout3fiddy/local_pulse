/**
 * `POST /api/v1/upload` — retired stub must return 410 with Python's
 * byte-exact body. Installed CLI binaries parse `detail.code` +
 * `detail.message` to surface the migration hint.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import {
  registerUploadGoneRoute,
  UPLOAD_RETIRED_BODY,
} from "../../../src/routes/v1/upload";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "http://localhost:8000";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerUploadGoneRoute(app);
  return app;
}

describe("POST /api/v1/upload", () => {
  test("returns 410 with the exact retired-endpoint body", async () => {
    const app = buildApp();
    const res = await app.request("/api/v1/upload", { method: "POST" });
    expect(res.status).toBe(410);
    const body = (await res.json()) as typeof UPLOAD_RETIRED_BODY;
    expect(body).toEqual(UPLOAD_RETIRED_BODY);
    expect(body.detail.error).toBe("endpoint_retired");
    expect(body.detail.message).toContain("/api/drafts");
    expect(body.detail.message).toContain("/api/drafts/{id}/publish");
    expect(body.detail.message).toContain("@localpulse/cli");
  });
});
