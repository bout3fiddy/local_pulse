/**
 * `/health` route.
 *
 * Port of `src/local_pulse/public_runtime/api/health_routes.py`. Accepts an
 * optional `getPool` accessor so the handler can probe the live database
 * when present and gracefully degrade when the pool is missing or broken.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";
import { getSettings } from "../config/env";
import type { PostgresClient } from "../db/pool";

export interface HealthRouteOptions {
  readonly getPool?: () => PostgresClient | null;
}

async function probeDatabase(sql: PostgresClient): Promise<string> {
  try {
    await sql`SELECT 1`;
    return "connected";
  } catch {
    return "error: unavailable";
  }
}

/**
 * Register `GET /health` onto *app*. The handler mirrors the Python body
 * shape: `{ status, service, database }` where `status === "healthy"` iff
 * the pool probe succeeded.
 */
export function registerHealthRoutes(
  app: Hono<AppEnv>,
  options: HealthRouteOptions = {},
): void {
  app.get("/health", async (c) => {
    let dbStatus = "no_pool";
    if (options.getPool) {
      const sql = options.getPool();
      if (sql) {
        dbStatus = await probeDatabase(sql);
      }
    }
    return c.json(
      {
        status: dbStatus === "connected" ? "healthy" : "degraded",
        service: getSettings().runtime.appName,
        database: dbStatus,
      },
      200,
    );
  });
}
