/**
 * `/health` route-module tests.
 *
 * Exercises the extracted `registerHealthRoutes` helper directly (independent
 * of `createApp`). The older inline-in-createApp test lives in
 * `tests/unit/health.test.ts` and will be retired once the coordinator WP
 * switches to the helper.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../src/app/createApp";
import { resetSettingsForTesting } from "../../src/config/env";
import type { PostgresClient } from "../../src/db/pool";
import { registerHealthRoutes } from "../../src/routes/health";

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
    SITE_URL: "http://localhost:8000",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
  });
});

describe("registerHealthRoutes", () => {
  test("degraded / no_pool when no accessor is provided", async () => {
    const app = new Hono<AppEnv>();
    registerHealthRoutes(app);
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({
      status: "degraded",
      service: "Local Pulse",
      database: "no_pool",
    });
  });

  test("healthy / connected when the probe succeeds", async () => {
    const fakeSql = (async () => [{ ok: 1 }]) as unknown as PostgresClient;
    const app = new Hono<AppEnv>();
    registerHealthRoutes(app, { getPool: () => fakeSql });
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({
      status: "healthy",
      service: "Local Pulse",
      database: "connected",
    });
  });

  test("degraded / error: unavailable when the probe throws", async () => {
    const fakeSql = (async () => {
      throw new Error("boom");
    }) as unknown as PostgresClient;
    const app = new Hono<AppEnv>();
    registerHealthRoutes(app, { getPool: () => fakeSql });
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({
      status: "degraded",
      service: "Local Pulse",
      database: "error: unavailable",
    });
  });
});
