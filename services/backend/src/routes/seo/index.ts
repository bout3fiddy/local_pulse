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
import { registerAgentSkillsRoutes } from "./well-known/agent-skills";
import { registerApiCatalogRoute } from "./well-known/api-catalog";
import { registerWellKnownCatchallRoute } from "./well-known/catchall";
import { registerLocalpulseAuditChecksRoute } from "./well-known/localpulse/audit-checks";
import { registerLocalpulseCharterRoute } from "./well-known/localpulse/charter";
import { registerLocalpulseEventExampleRoute } from "./well-known/localpulse/event-example";
import { registerLocalpulseEventSchemaRoute } from "./well-known/localpulse/event-schema";
import { registerLocalpulseManifestRoute } from "./well-known/localpulse/manifest";
import { registerMcpServerCardRoute } from "./well-known/mcp-server-card";

export function registerSeoRoutes(app: Hono<AppEnv>): void {
  registerRobotsRoute(app);
  registerSitemapRoute(app);
  registerIndexNowRoute(app);
  registerServiceWorkerRoute(app);
  registerEventSeoRoutes(app);
  // Specific well-known routes must come before the `/.well-known/*`
  // catch-all, and all of them must come before the SPA `/*` catch-all.
  registerMcpServerCardRoute(app);
  registerApiCatalogRoute(app);
  registerAgentSkillsRoutes(app);
  registerLocalpulseManifestRoute(app);
  registerLocalpulseEventSchemaRoute(app);
  registerLocalpulseAuditChecksRoute(app);
  registerLocalpulseCharterRoute(app);
  registerLocalpulseEventExampleRoute(app);
  registerWellKnownCatchallRoute(app);
  // Must be last — the `/*` catch-all absorbs any unmatched path.
  registerSpaRoutes(app);
}

export { registerEventSeoRoutes } from "./events";
export { registerIndexNowRoute } from "./indexnow";
export { registerRobotsRoute } from "./robots";
export { registerSitemapRoute } from "./sitemap";
export { registerSpaRoutes } from "./spa";
