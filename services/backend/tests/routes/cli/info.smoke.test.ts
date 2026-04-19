/**
 * Smoke test for `GET /api/cli/info`. Mirrors the Python
 * `cli_read_routes.py::get_cli_info` envelope shape so the installed CLI
 * keeps parsing the response with the shipped `parseCliInfoResult`.
 */
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { registerCliInfoRoute } from "../../../src/routes/cli/info";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "https://localpulse.nl";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

describe("GET /api/cli/info", () => {
  test("returns envelope matching Python cli_read_routes.py", async () => {
    const app = new Hono<AppEnv>();
    registerCliInfoRoute(app);
    const res = await app.request("/api/cli/info");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body).toEqual({
      version: "v1",
      mode: "read_write",
      surface: "rest",
      links: {
        onboarding_url: "https://localpulse.nl/dev",
        website_url: "https://localpulse.nl/",
      },
    });
  });
});
