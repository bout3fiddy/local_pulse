/**
 * `GET /api/v1/token/verify` — returns `{ authenticated, email }`.
 *
 * Uses LOCAL_MODE + AUTH_BYPASS to short-circuit the auth middleware so
 * we can assert the response shape without standing up a JWT signer or
 * the CLI-token table.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { resetBypassWarningForTesting } from "../../../src/auth/bypass";
import { registerTokenVerifyRoute } from "../../../src/routes/v1/token-verify";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "http://localhost:8000";
  process.env.APP_NAME = "Local Pulse";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.AUTH_BYPASS_USER_EMAIL = "local-dev@example.com";
  process.env.AUTH_BYPASS_USER_ID = "00000000-0000-0000-0000-000000000001";
  resetSettingsForTesting();
  resetBypassWarningForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerTokenVerifyRoute(app);
  return app;
}

describe("GET /api/v1/token/verify", () => {
  test("returns the authenticated user's email", async () => {
    const app = buildApp();
    const res = await app.request("/api/v1/token/verify");
    expect(res.status).toBe(200);
    const body = (await res.json()) as { authenticated: boolean; email: string };
    expect(body).toEqual({
      authenticated: true,
      email: "local-dev@example.com",
    });
  });
});
