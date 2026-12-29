/**
 * SEO / HTML / catalog feeds / sitemap / indexnow / SPA surface.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { registerCatalogRoutes } from "../catalog";
import { registerServiceWorkerRoute } from "../static/sw";
import { registerEventSeoRoutes } from "./events";
import { registerIndexNowRoute } from "./indexnow";
import { registerLlmsTxtRoute } from "./llms-txt";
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
import { registerSecurityTxtRoute } from "./well-known/security-txt";

export function registerSeoRoutes(app: Hono<AppEnv>): void {
  registerRobotsRoute(app);
  registerLlmsTxtRoute(app);
  registerSitemapRoute(app);
  registerIndexNowRoute(app);
  registerServiceWorkerRoute(app);
  registerEventSeoRoutes(app);
  registerMcpServerCardRoute(app);
  registerApiCatalogRoute(app);
  registerAgentSkillsRoutes(app);
  registerLocalpulseManifestRoute(app);
  registerLocalpulseEventSchemaRoute(app);
  registerLocalpulseAuditChecksRoute(app);
  registerLocalpulseCharterRoute(app);
  registerLocalpulseEventExampleRoute(app);
  registerSecurityTxtRoute(app);
  registerWellKnownCatchallRoute(app);
  // Catalog feeds (/catalog.json, /:city.json, /:city.ics) before SPA catch-all.
  registerCatalogRoutes(app);
  // Must be last — the `/*` catch-all absorbs any unmatched path.
  registerSpaRoutes(app);
}

export { registerCatalogRoutes } from "../catalog";
export { registerEventSeoRoutes } from "./events";
export { registerIndexNowRoute } from "./indexnow";
export { registerRobotsRoute } from "./robots";
export { registerSitemapRoute } from "./sitemap";
export { registerSpaRoutes } from "./spa";
