/**
 * Catch-all for `/.well-known/*` — returns 404 JSON for any path not
 * handled by a specific well-known route registered earlier in
 * `registerSeoRoutes`. Without this, the SPA fallback would serve the
 * HTML shell for unknown well-known paths, which agent-readiness
 * scanners interpret as "soft-404".
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { simpleError } from "../../../shared/error-responses";

export function registerWellKnownCatchallRoute(app: Hono<AppEnv>): void {
  app.get("/.well-known/*", (c) => {
    c.header("Cache-Control", "public, max-age=60");
    return c.json(simpleError("Not found"), 404);
  });
}
