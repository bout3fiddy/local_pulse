/**
 * Backend entrypoint.
 *
 * Boot order:
 *   1. Load settings (Zod validation). Bun auto-loads `.env` before process start.
 *   2. Initialize observability (Sentry or noop).
 *   3. Connect Postgres pool and run pending migrations.
 *   4. Build the read-only Hono app and start a Bun server on `PORT` (default 8080).
 *
 * On graceful shutdown (SIGINT/SIGTERM) we close the pool and exit 0.
 */

import { createApp } from "./app/createApp";
import { EDGE_TAG_PAGE } from "./config/constants";
import { getSettings } from "./config/env";
import { closePool, getPool } from "./db/pool";
import { runStartupMigrations } from "./migrations/runner";
import { getObservabilityProvider } from "./observability/provider";
import { purgeEdgeTags } from "./services/edge-cache/purge";

const SERVICE_NAME = "backend";

// Railway keeps the old container serving until this one is healthy, and it can
// refill the edge with old HTML meanwhile. The second purge covers that overlap.
const DEPLOY_PURGE_DELAYS_MS = [20_000, 120_000];

function schedulePurgeAfterDeploy(): void {
  for (const delay of DEPLOY_PURGE_DELAYS_MS) {
    setTimeout(async () => {
      const outcome = await purgeEdgeTags([EDGE_TAG_PAGE]);
      if (outcome.status === "failed") {
        console.error(`[edge-cache] Purge after deploy: ${outcome.reason}`);
      } else {
        console.info(`[edge-cache] Purge after deploy: ${outcome.status}`);
      }
    }, delay).unref();
  }
}

async function main(): Promise<void> {
  const settings = getSettings();
  getObservabilityProvider().init({ serviceName: SERVICE_NAME });

  const sql = getPool();
  const applied = await runStartupMigrations(sql, { appliedBy: SERVICE_NAME });
  if (applied.length > 0) {
    console.info(
      `Applied ${applied.length} pending startup migration(s): ${applied.join(", ")}`,
    );
  }

  const app = createApp({
    serviceName: SERVICE_NAME,
    getPool: () => sql,
  });

  const port = Number.parseInt(process.env.PORT ?? "8080", 10);
  const server = Bun.serve({ port, fetch: app.fetch });

  console.info(
    `${settings.runtime.appName} backend listening on http://${server.hostname}:${server.port}`,
  );

  schedulePurgeAfterDeploy();

  const shutdown = async (signal: string): Promise<void> => {
    console.info(`Received ${signal}, shutting down...`);
    try {
      server.stop();
    } catch (err) {
      console.error("server.stop() failed:", err);
    }
    try {
      await closePool();
    } catch (err) {
      console.error("closePool() failed:", err);
    }
    process.exit(0);
  };
  process.on("SIGINT", () => void shutdown("SIGINT"));
  process.on("SIGTERM", () => void shutdown("SIGTERM"));
}

main().catch((err: unknown) => {
  console.error("Backend startup failed:", err);
  process.exit(1);
});
