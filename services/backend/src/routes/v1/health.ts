/**
 * `GET /api/v1/health` — ingestion-style health probe.
 *
 * Emits `{ status, version, database_connected }`. The root `/health`
 * (mounted in `createApp.ts`) has a different shape — both live side-by-side
 * so old CLI deploy scripts keep working.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";

// Ingestion API version emitted in the health response.
const INGESTION_VERSION = "2.0.0";

export function registerV1HealthRoute(app: Hono<AppEnv>): void {
  app.get("/api/v1/health", async () => {
    let dbConnected = false;
    try {
      const sql = getPool();
      await sql`SELECT 1`;
      dbConnected = true;
    } catch {
      dbConnected = false;
    }
    const body = {
      status: dbConnected ? "healthy" : "degraded",
      version: INGESTION_VERSION,
      database_connected: dbConnected,
    };
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  });
}

export { INGESTION_VERSION };
