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
import { getSettings } from "./config/env";
import { closePool, getPool } from "./db/pool";
import { runStartupMigrations } from "./migrations/runner";
import { getObservabilityProvider } from "./observability/provider";

const SERVICE_NAME = "backend";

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
