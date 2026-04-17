/**
 * Aggregate registrar for the `/api/cli/*` surface.
 *
 * Importers call `registerCliRoutes(app)` exactly once during boot. The
 * layering keeps `createApp.ts` free of per-domain imports (the caller
 * owns the mount order).
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { registerCliEventRoutes } from "./events";
import { registerCliInfoRoute } from "./info";
import { registerCliTokenRoutes } from "./tokens";

export function registerCliRoutes(app: Hono<AppEnv>): Hono<AppEnv> {
  registerCliInfoRoute(app);
  // Drafts: the CLI hits /api/drafts/* (same surface as the webapp),
  // authenticated via CLI token. The shared `authRequired` middleware
  // dispatches on token prefix, so `registerDraftRoutes` (WP-08) covers
  // both the webapp and the CLI. No /api/cli/drafts aliases needed —
  // Python never had them either.
  registerCliEventRoutes(app);
  registerCliTokenRoutes(app);
  return app;
}
