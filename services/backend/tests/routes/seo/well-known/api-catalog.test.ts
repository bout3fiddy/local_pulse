/**
 * API Catalog (RFC 9727) — route + builder tests.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import {
  buildApiCatalog,
  registerApiCatalogRoute,
} from "../../../../src/routes/seo/well-known/api-catalog";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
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

describe("buildApiCatalog", () => {
  test("emits two linkset entries rooted at siteUrl", () => {
    const catalog = buildApiCatalog("https://localpulse.nl");
    expect(catalog.linkset).toHaveLength(2);

    const [mcp, rest] = catalog.linkset;
    expect(mcp?.anchor).toBe("https://localpulse.nl/mcp");
    expect(mcp?.["service-desc"]).toEqual([
      {
        href: "https://localpulse.nl/.well-known/mcp/server-card.json",
        type: "application/json",
      },
    ]);
    expect(mcp?.status).toEqual([
      { href: "https://localpulse.nl/mcp/health", type: "application/json" },
    ]);

    expect(rest?.anchor).toBe("https://localpulse.nl/api/events");
    // REST group intentionally omits service-desc — no OpenAPI spec exists.
    expect(rest?.["service-desc"]).toBeUndefined();
    expect(rest?.status).toEqual([
      { href: "https://localpulse.nl/health", type: "application/json" },
    ]);
  });

  test("service-doc points at the machine-readable manifest, never at /dev (which is a JS-only SPA)", () => {
    const catalog = buildApiCatalog("https://localpulse.nl");
    for (const entry of catalog.linkset) {
      const docLinks = entry["service-doc"];
      if (!Array.isArray(docLinks)) continue;
      for (const link of docLinks) {
        expect(link.href).toBe(
          "https://localpulse.nl/.well-known/localpulse/index.json",
        );
        expect(link.href).not.toContain("/dev");
      }
    }
  });

  test("service-meta surfaces the JSON Schema (and audit-checks for the REST anchor)", () => {
    const catalog = buildApiCatalog("https://localpulse.nl");
    const [mcp, rest] = catalog.linkset;
    expect(mcp?.["service-meta"]).toEqual([
      {
        href: "https://localpulse.nl/.well-known/localpulse/event-schema.json",
        type: "application/schema+json",
      },
    ]);
    expect(rest?.["service-meta"]).toEqual([
      {
        href: "https://localpulse.nl/.well-known/localpulse/event-schema.json",
        type: "application/schema+json",
      },
      {
        href: "https://localpulse.nl/.well-known/localpulse/audit-checks.json",
        type: "application/json",
      },
    ]);
  });
});

describe("GET /.well-known/api-catalog", () => {
  test("serves application/linkset+json with linkset", async () => {
    const app = new Hono<AppEnv>();
    registerApiCatalogRoute(app);
    const res = await app.request("/.well-known/api-catalog");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toBe("application/linkset+json");
    const body = (await res.json()) as { linkset: unknown[] };
    expect(Array.isArray(body.linkset)).toBe(true);
    expect(body.linkset.length).toBeGreaterThan(0);
  });
});
