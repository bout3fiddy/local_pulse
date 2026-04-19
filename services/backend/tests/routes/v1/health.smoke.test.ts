/**
 * Smoke test for `GET /api/v1/health`. Pydantic `HealthResponse` shape
 * carries `{status, version, database_connected}` so scripts that parse
 * this endpoint on CI or deploy keep working after cutover.
 */
import { afterAll, beforeAll, describe, expect, mock, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

mock.module("../../../src/db/pool", () => ({
  getPool: () => {
    // Simulate a live connection: the route expects a template-tag
    // function that resolves without throwing for `SELECT 1`.
    const sql = ((_strings: TemplateStringsArray) => Promise.resolve([])) as unknown as (
      _: TemplateStringsArray,
    ) => Promise<unknown[]>;
    return sql as unknown;
  },
  closePool: async () => {},
  resetPoolForTesting: () => {},
}));

const { registerV1HealthRoute, INGESTION_VERSION } = await import(
  "../../../src/routes/v1/health"
);

describe("GET /api/v1/health", () => {
  test("returns {status, version, database_connected}", async () => {
    const app = new Hono<AppEnv>();
    registerV1HealthRoute(app);
    const res = await app.request("/api/v1/health");
    expect(res.status).toBe(200);
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.status).toBe("healthy");
    expect(body.version).toBe(INGESTION_VERSION);
    expect(body.database_connected).toBe(true);
  });
});
