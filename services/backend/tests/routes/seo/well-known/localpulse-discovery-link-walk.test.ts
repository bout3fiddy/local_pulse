import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLlmsTxtRoute } from "../../../../src/routes/seo/llms-txt";
import { registerAgentSkillsRoutes } from "../../../../src/routes/seo/well-known/agent-skills";
import { registerApiCatalogRoute } from "../../../../src/routes/seo/well-known/api-catalog";
import { registerLocalpulseManifestRoute } from "../../../../src/routes/seo/well-known/localpulse/manifest";
import { registerMcpServerCardRoute } from "../../../../src/routes/seo/well-known/mcp-server-card";

const SITE_URL = "https://localpulse.nl";
const SKIPPED_RELS = new Set([
  "catalog",
  "city-feed-json",
  "city-feed-ics",
  "mcp",
  "events-rest",
  "event-page",
  "sitemap",
  "robots",
  "health",
  "mcp-health",
]);

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

function buildApp(): Hono<AppEnv> {
  const app = new Hono<AppEnv>();
  registerLlmsTxtRoute(app);
  registerMcpServerCardRoute(app);
  registerApiCatalogRoute(app);
  registerAgentSkillsRoutes(app);
  registerLocalpulseManifestRoute(app);
  return app;
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL,
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

describe("manifest link-walk", () => {
  test("every well-known surface advertised by the manifest returns 200 with the declared content-type", async () => {
    const app = buildApp();
    const manifestRes = await app.request("/.well-known/localpulse/index.json");
    expect(manifestRes.status).toBe(200);
    const manifest = (await manifestRes.json()) as {
      surfaces: Array<{ rel: string; href: string; type: string }>;
    };

    expect(manifest.surfaces.length).toBeGreaterThan(0);

    for (const surface of manifest.surfaces) {
      if (SKIPPED_RELS.has(surface.rel)) continue;

      const url = new URL(surface.href);
      const res = await app.request(url.pathname);
      expect(res.status).toBe(200);
      const actualType = res.headers.get("Content-Type") ?? "";
      const expectedToken = surface.type.split(";")[0]!.trim();
      expect(actualType).toContain(expectedToken);
    }
  });

  test("agent-skills index lists the read-only catalog skills", async () => {
    const app = buildApp();
    const indexRes = await app.request("/.well-known/agent-skills/index.json");
    const index = (await indexRes.json()) as {
      skills: Array<{ name: string; sha256: string; url: string }>;
    };
    expect(index.skills.map((s) => s.name).sort()).toEqual([
      "browse-events",
      "localpulse-overview",
    ]);
  });
});
