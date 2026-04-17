/**
 * SEO / HTML / sitemap / indexnow / SPA surface.
 *
 * `registerSeoRoutes` mounts everything that crawlers and browsers hit
 * directly. Routes are intentionally registered in this order so Hono's
 * matcher resolves the specific paths (`/robots.txt`, `/sitemap.xml`,
 * IndexNow key, event detail) before the SPA catch-all.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { registerServiceWorkerRoute } from "../static/sw";
import { registerEventSeoRoutes } from "./events";
import { registerIndexNowRoute } from "./indexnow";
import { registerRobotsRoute } from "./robots";
import { registerSitemapRoute } from "./sitemap";
import { registerSpaRoutes } from "./spa";

export function registerSeoRoutes(app: Hono<AppEnv>): void {
  registerRobotsRoute(app);
  registerSitemapRoute(app);
  registerIndexNowRoute(app);
  registerServiceWorkerRoute(app);
  registerEventSeoRoutes(app);
  // Must be last — the `/*` catch-all absorbs any unmatched path.
  registerSpaRoutes(app);
}

export { registerEventSeoRoutes } from "./events";
export { registerIndexNowRoute } from "./indexnow";
export { registerRobotsRoute } from "./robots";
export { registerSitemapRoute } from "./sitemap";
export { registerSpaRoutes } from "./spa";
