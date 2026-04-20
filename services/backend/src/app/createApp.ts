/**
 * Hono app factory.
 *
 * Middleware order:
 *   Sentry → GZip → CORS → canonical-host → security-headers → trailing-slash
 *   → (route mounting)
 *
 * Route mounting order matters — Hono's matcher resolves in registration
 * order, so specific paths land before catch-alls. The SEO router mounts
 * a `/*` SPA fallback; it always runs last.
 */

import { Hono } from "hono";

import { getSettings } from "../config/env";
import type { PostgresClient } from "../db/pool";
import type { AuthContextVars } from "../middleware/auth";
import type { ValidationContextVars } from "../middleware/validate";
import { gzipMiddleware } from "../middleware/gzip";
import {
  canonicalHost,
  corsMiddleware,
  securityHeaders,
} from "../middleware/security";
import { trailingSlashRedirect } from "../middleware/trailing-slash";
import { getObservabilityProvider } from "../observability/provider";
import type { AsyncStorageClient } from "../storage/async";
import type { AvatarStorageClient } from "../services/users/avatar";
import type { PosterStorage } from "../services/edit/poster-storage";

import { registerHealthRoutes } from "../routes/health";
import { registerStaticRoutes } from "../routes/static";
import { registerAuthRoutes } from "../routes/auth";
import { registerVenueRoutes } from "../routes/venues";
import { registerReviewerRoutes } from "../routes/reviewer";
import { registerLikeRoutes } from "../routes/likes";
import { registerEventRoutes } from "../routes/events";
import { registerUserRoutes } from "../routes/users";
import { registerEditRoutes } from "../routes/edit";
import { registerDraftRoutes } from "../routes/drafts";
import { registerV1Routes } from "../routes/v1";
import { registerCliRoutes } from "../routes/cli";
import { registerDeviceAuthRoutes } from "../routes/auth-device";
import { registerMcpRoutes } from "../routes/mcp";
import { registerPosterRoutes } from "../routes/posters";
import { registerSeoRoutes } from "../routes/seo";

export type AppEnv = {
  Variables: AuthContextVars & ValidationContextVars;
};

export interface CreateAppOptions {
  readonly serviceName?: string;
  /** Pool accessor. Required for every route that reads or writes. */
  readonly getPool?: () => PostgresClient | null;
  /** Async R2 client for drafts + publish. Tests inject a fake. */
  readonly asyncStorage?: AsyncStorageClient;
  /** R2-backed avatar storage (put + presign). Tests inject a fake. */
  readonly avatarStorage?: AvatarStorageClient;
  /** Poster storage adapter used by the edit media path. */
  readonly posterStorage?: PosterStorage;
  /**
   * When true, mount every domain router. Defaults to true for
   * production; tests that only exercise middleware pass `false`.
   */
  readonly mountDomainRoutes?: boolean;
}

/** Build a Hono app with shared middleware + all domain routers. */
export function createApp(options: CreateAppOptions = {}): Hono<AppEnv> {
  const serviceName = options.serviceName ?? "backend";
  const settings = getSettings();

  // Idempotent — init guard lives in the provider.
  getObservabilityProvider().init({ serviceName });

  const app = new Hono<AppEnv>();

  app.use("*", gzipMiddleware());
  app.use("*", corsMiddleware());
  if (!settings.dev.localMode) {
    app.use("*", canonicalHost());
  }
  app.use("*", securityHeaders());
  app.use("*", trailingSlashRedirect());

  // /health stays first so Railway's probe resolves before any user traffic.
  registerHealthRoutes(app, { getPool: options.getPool });

  if (options.mountDomainRoutes === false) return app;

  registerStaticRoutes(app);

  // Public + auth-optional reads.
  registerAuthRoutes(app);
  registerLikeRoutes(app);
  registerEventRoutes(app);

  // Authenticated owner / CLI surface.
  registerVenueRoutes(app);
  registerReviewerRoutes(app);
  if (options.avatarStorage) {
    registerUserRoutes(app, { storage: options.avatarStorage });
  }
  registerEditRoutes(app, { storage: options.posterStorage });
  registerDraftRoutes(app, { storage: options.asyncStorage });

  // CLI + v1 legacy.
  registerV1Routes(app);
  registerCliRoutes(app);
  registerDeviceAuthRoutes(app);

  // Read-only MCP (CORS-restricted to the canonical host).
  registerMcpRoutes(app);

  // R2 poster proxy before SEO's `/*` catch-all.
  registerPosterRoutes(app);

  // SEO + SPA fallback — must be last.
  registerSeoRoutes(app);

  return app;
}
