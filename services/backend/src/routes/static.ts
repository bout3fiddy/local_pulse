/**
 * Static asset helper routes.
 *
 * Returns HTTP 204 (no content) to suppress favicon 404s.
 * Poster/frontend static serving belongs in a later WP.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../app/createApp";

export function registerStaticRoutes(app: Hono<AppEnv>): void {
  app.get("/favicon.ico", (c) => c.body(null, 204));
}
