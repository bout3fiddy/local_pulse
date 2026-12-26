import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import {
  buildCapabilityManifest,
  registerLocalpulseManifestRoute,
} from "../../../../src/routes/seo/well-known/localpulse/manifest";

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

describe("buildCapabilityManifest", () => {
  test("emits identity, version, surfaces, read-only cli sections rooted at siteUrl", () => {
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    expect(manifest.name).toBe("Local Pulse");
    expect(manifest.site_url).toBe("https://localpulse.nl");
    expect(manifest.version.cli).toBe("0.20.0");
    expect(manifest.version.mcp_protocol).toBe("2025-03-26");
    expect(manifest.human_doc.href).toBe("https://localpulse.nl/dev");
    expect(manifest.cli.package).toBe("@localpulse/cli");
    expect(manifest.cli.version).toBe("0.20.0");
    expect(manifest.cli.read_only).toBe(true);
  });

  test("surfaces include catalog feeds, MCP, REST, and discovery endpoints", () => {
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    const rels = new Set(manifest.surfaces.map((s) => s.rel));
    for (const rel of [
      "catalog",
      "city-feed-json",
      "city-feed-ics",
      "agent-skills",
      "mcp",
      "mcp-server-card",
      "api-catalog",
      "events-rest",
      "event-page",
      "sitemap",
      "robots",
      "health",
      "mcp-health",
    ]) {
      expect(rels.has(rel)).toBe(true);
    }
    for (const surface of manifest.surfaces) {
      expect(surface.href.startsWith("https://localpulse.nl/")).toBe(true);
      expect(surface.type.length).toBeGreaterThan(0);
    }
  });

  test("URI templates preserve braces without percent-encoding", () => {
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    const eventPage = manifest.surfaces.find((s) => s.rel === "event-page");
    expect(eventPage!.href).toBe("https://localpulse.nl/events/{city}/e/{slug}");
    const cityJson = manifest.surfaces.find((s) => s.rel === "city-feed-json");
    expect(cityJson!.href).toBe("https://localpulse.nl/{city}.json");
  });
});

describe("GET /.well-known/localpulse/index.json", () => {
  test("serves JSON 200 with the manifest body", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseManifestRoute(app);
    const res = await app.request("/.well-known/localpulse/index.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.name).toBe("Local Pulse");
  });
});
