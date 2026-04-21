/**
 * End-to-end discovery walk — fetch the manifest, follow every advertised
 * `.well-known` surface in-process, assert each returns 200 with the
 * declared content-type. The "minimum HTTP calls" agent-onboarding goal
 * fails the moment one of these links 404s or returns a wrong content
 * type, so this test is the load-bearing contract.
 *
 * Surfaces outside `/.well-known/*` (events JSON, sitemap, health,
 * robots, mcp endpoint) are owned by other test suites — this walk
 * skips them and asserts only that the manifest *advertises* them.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerAgentSkillsRoutes } from "../../../../src/routes/seo/well-known/agent-skills";
import { registerApiCatalogRoute } from "../../../../src/routes/seo/well-known/api-catalog";
import { registerLocalpulseAuditChecksRoute } from "../../../../src/routes/seo/well-known/localpulse/audit-checks";
import { registerLocalpulseCharterRoute } from "../../../../src/routes/seo/well-known/localpulse/charter";
import { registerLocalpulseEventExampleRoute } from "../../../../src/routes/seo/well-known/localpulse/event-example";
import { registerLocalpulseEventSchemaRoute } from "../../../../src/routes/seo/well-known/localpulse/event-schema";
import { registerLocalpulseManifestRoute } from "../../../../src/routes/seo/well-known/localpulse/manifest";
import { registerMcpServerCardRoute } from "../../../../src/routes/seo/well-known/mcp-server-card";

const SITE_URL = "https://localpulse.nl";
const SKIPPED_RELS = new Set([
  "mcp", // owned by mcp/dispatcher tests
  "events-rest", // owned by api/events tests
  "event-page", // URI template `{city}/{slug}` — not a direct GET target
  "sitemap", // owned by sitemap.test.ts
  "robots", // owned by robots.test.ts
  "health", // owned by health route tests
  "mcp-health", // owned by mcp/health tests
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
  registerMcpServerCardRoute(app);
  registerApiCatalogRoute(app);
  registerAgentSkillsRoutes(app);
  registerLocalpulseManifestRoute(app);
  registerLocalpulseEventSchemaRoute(app);
  registerLocalpulseAuditChecksRoute(app);
  registerLocalpulseCharterRoute(app);
  registerLocalpulseEventExampleRoute(app);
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
      if (res.status !== 200) {
        throw new Error(
          `manifest surface ${surface.rel} (${surface.href}) returned ${res.status}`,
        );
      }
      const actualType = res.headers.get("Content-Type") ?? "";
      // Compare on the media-type token only (charset suffixes vary).
      const expectedToken = surface.type.split(";")[0]!.trim();
      if (!actualType.includes(expectedToken)) {
        throw new Error(
          `manifest surface ${surface.rel} content-type mismatch: declared ${surface.type}, served ${actualType}`,
        );
      }
    }
  });

  test("agent-skills index lists exactly the bodies the surface returns", async () => {
    const app = buildApp();
    const indexRes = await app.request("/.well-known/agent-skills/index.json");
    const index = (await indexRes.json()) as {
      skills: Array<{ name: string; sha256: string; url: string }>;
    };
    // overview, search-events, publish-draft.
    expect(index.skills.map((s) => s.name).sort()).toEqual(
      ["localpulse-overview", "publish-draft", "search-events"],
    );
  });
});
