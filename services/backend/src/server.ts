/**
 * Backend entrypoint.
 *
 * Boot order:
 *   1. Load settings (Zod validation). Bun auto-loads `.env` before process start.
 *   2. Initialize observability (Sentry or noop).
 *   3. Connect Postgres pool and run pending migrations.
 *   4. Build the Hono app and start a Bun server on `PORT` (default 8080).
 *
 * On graceful shutdown (SIGINT/SIGTERM) we close the pool and exit 0.
 */

import { createApp } from "./app/createApp";
import { getSettings } from "./config/env";
import { closePool, getPool } from "./db/pool";
import { initEncoder } from "./embeddings/encoder";
import { runStartupMigrations } from "./migrations/runner";
import { getObservabilityProvider } from "./observability/provider";
import {
  asyncClientPosterStorage,
  defaultPosterStorage,
  type PosterStorage,
} from "./services/edit/poster-storage";
import { createAsyncR2Client } from "./storage/async-s3";
import type { AsyncStorageClient } from "./storage/async";
import { r2AvatarClient } from "./storage/s3-avatar-client";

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

  const asyncR2 = createAsyncR2Client();
  const app = createApp({
    serviceName: SERVICE_NAME,
    getPool: () => sql,
    asyncStorage: asyncR2,
    avatarStorage: r2AvatarClient,
    posterStorage: resolvePosterStorage(asyncR2, settings.r2.bucketName),
  });

  // Warm the embedding model so the first search query doesn't cold-boot
  // ONNX on the request path. Non-blocking: the server still binds the
  // port while the model downloads / loads in the background. Search
  // queries arriving before init completes fall back to BM25-only.
  void initEncoder().catch((err: unknown) => {
    console.warn(
      "Embedding encoder failed to preload — search will run BM25-only until the model is available:",
      err,
    );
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

/**
 * Wire the async R2 client into the poster-storage adapter used by
 * `/api/poster/:posterId/media` upload + replace handlers. If
 * `R2_BUCKET_NAME` is unset (local dev without R2), fall back to the
 * placeholder that surfaces a descriptive error instead of silently
 * dropping writes.
 */
function resolvePosterStorage(
  client: AsyncStorageClient,
  bucketName: string | undefined,
): PosterStorage {
  if (!bucketName) return defaultPosterStorage();
  return asyncClientPosterStorage({ client, bucketName });
}

main().catch((err: unknown) => {
  console.error("Backend startup failed:", err);
  process.exit(1);
});
