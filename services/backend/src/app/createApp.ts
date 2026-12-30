/**
 * Hono app factory — public HTTP server. Read-only, except for the anonymous
 * daily totals behind `POST /api/count`.
 *
 * Middleware order:
 *   GZip → CORS → canonical-host → security-headers → edge-cache
 *   → trailing-slash → (route mounting)
 *
 * Route mounting order matters — Hono's matcher resolves in registration
 * order, so specific paths land before catch-alls. The SEO router mounts
 * catalog feeds and the `/*` SPA fallback last.
 */

import { Hono } from "hono";

import { getSettings } from "../config/env";
import type { PostgresClient } from "../db/pool";
import type { ValidationContextVars } from "../middleware/validate";
import { edgeCacheHeaders } from "../middleware/edge-cache";
import { gzipMiddleware } from "../middleware/gzip";
import {
  canonicalHost,
  corsMiddleware,
  securityHeaders,
} from "../middleware/security";
import { trailingSlashRedirect } from "../middleware/trailing-slash";
import { getObservabilityProvider } from "../observability/provider";

import { registerCountRoutes } from "../routes/counts";
import { registerHealthRoutes } from "../routes/health";
import { registerStaticRoutes } from "../routes/static";
import { registerEventRoutes } from "../routes/events";
import { registerMcpRoutes } from "../routes/mcp";
import { registerPosterRoutes } from "../routes/posters";
import { registerSeoRoutes } from "../routes/seo";

export type AppEnv = {
  Variables: ValidationContextVars;
};

export interface CreateAppOptions {
  readonly serviceName?: string;
  /** Pool accessor. Required for /health DB probe. */
  readonly getPool?: () => PostgresClient | null;
  /**
   * When true, mount every domain router. Defaults to true for
   * production; tests that only exercise middleware pass `false`.
   */
  readonly mountDomainRoutes?: boolean;
}

/** Build a read-only Hono app with shared middleware + public catalog routers. */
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
  app.use("*", edgeCacheHeaders());
  app.use("*", trailingSlashRedirect());

  // /health stays first so Railway's probe resolves before any user traffic.
  registerHealthRoutes(app, { getPool: options.getPool });

  if (options.mountDomainRoutes === false) return app;

  registerStaticRoutes(app);

  // Public read-only events API.
  registerEventRoutes(app);

  // Anonymous daily totals (the only public write).
  registerCountRoutes(app);

  // Read-only MCP (CORS-restricted to the canonical host).
  registerMcpRoutes(app);

  // R2 poster proxy before SEO's `/*` catch-all.
  registerPosterRoutes(app);

  // Catalog feeds (/catalog.json, /:city.json, /:city.ics) + SEO + SPA fallback.
  registerSeoRoutes(app);

  return app;
}
