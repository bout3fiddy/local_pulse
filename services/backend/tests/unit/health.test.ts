/**
 * /health response-body test.
 *
 * The Python route returns:
 *   { status, service, database }
 * where `status` is "healthy" when the pool probe succeeded and "degraded"
 * otherwise. When `db.pool` is None, `database = "no_pool"` and
 * `status = "degraded"`. We mirror that byte-shape here.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { createApp } from "../../src/app/createApp";
import { resetSettingsForTesting } from "../../src/config/env";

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

describe("/health", () => {
  test("returns no_pool / degraded body when no pool accessor provided", async () => {
    const app = createApp({ serviceName: "backend" });
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body).toEqual({
      status: "degraded",
      service: "Local Pulse",
      database: "no_pool",
    });
  });

  test("reports connected / healthy when the pool probe succeeds", async () => {
    // Minimal stub — we only use the tagged-template call shape for SELECT 1.
    const fakeSql = (async () => [{ ok: 1 }]) as unknown as ReturnType<
      typeof Symbol
    >;
    const app = createApp({
      serviceName: "backend",
      getPool: () =>
        fakeSql as unknown as import("../../src/db/pool").PostgresClient,
    });
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body).toEqual({
      status: "healthy",
      service: "Local Pulse",
      database: "connected",
    });
  });

  test("reports error: unavailable / degraded when probe throws", async () => {
    const fakeSql = async () => {
      throw new Error("boom");
    };
    const app = createApp({
      serviceName: "backend",
      getPool: () =>
        fakeSql as unknown as import("../../src/db/pool").PostgresClient,
    });
    const res = await app.request("/health");
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body).toEqual({
      status: "degraded",
      service: "Local Pulse",
      database: "error: unavailable",
    });
  });
});
