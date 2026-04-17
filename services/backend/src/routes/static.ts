/**
 * Static asset helper routes.
 *
 * Port of `src/local_pulse/public_runtime/api/static_routes.py`. The
 * Python route returns HTTP 204 (no content) to suppress favicon 404s;
 * we mirror that exactly. Poster/frontend static serving belongs in a
 * later WP.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";

export function registerStaticRoutes(app: Hono<AppEnv>): void {
  app.get("/favicon.ico", (c) => c.body(null, 204));
}
