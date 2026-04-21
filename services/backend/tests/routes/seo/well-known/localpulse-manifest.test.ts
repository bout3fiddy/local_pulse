/**
 * Capability manifest at `/.well-known/localpulse/index.json`.
 */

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
  test("emits identity, version, surfaces, cli sections rooted at siteUrl", () => {
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    expect(manifest.name).toBe("Local Pulse");
    expect(manifest.site_url).toBe("https://localpulse.nl");
    expect(manifest.version.cli).toMatch(/^\d+\.\d+\.\d+$/);
    expect(manifest.version.mcp_protocol).toBe("2025-03-26");
    expect(manifest.human_doc.href).toBe("https://localpulse.nl/dev");
    expect(manifest.human_doc.note).toContain("client-rendered");
    expect(manifest.cli.package).toBe("@localpulse/cli");
    expect(manifest.cli.version).toBe(manifest.version.cli);
    expect(manifest.cli.auth.token_format).toContain("lp_cli_");
    expect(manifest.cli.auth.env_var).toBe("LP_TOKEN");
    expect(manifest.cli.auth.token_mint_url).toBe("https://localpulse.nl/dev");
  });

  test("cli.auth.device_flow advertises the RFC 8628 endpoints rooted at siteUrl", async () => {
    const { DEVICE_CODE, DEVICE_CODE_PATHS } = await import(
      "@localpulse/api-contracts"
    );
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    expect(manifest.cli.auth.device_flow).toEqual({
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      initiate_url: `https://localpulse.nl${DEVICE_CODE_PATHS.CODE}`,
      poll_url: `https://localpulse.nl${DEVICE_CODE_PATHS.TOKEN}`,
      verification_uri: "https://localpulse.nl/dev",
      cli_command: "localpulse auth login --device",
      note: expect.stringContaining("RFC 8628"),
    });
  });

  test("cli.auth.device_flow URLs track the configured siteUrl", () => {
    const manifest = buildCapabilityManifest("https://staging.example.test");
    expect(manifest.cli.auth.device_flow.initiate_url.startsWith(
      "https://staging.example.test/",
    )).toBe(true);
    expect(manifest.cli.auth.device_flow.poll_url.startsWith(
      "https://staging.example.test/",
    )).toBe(true);
    expect(manifest.cli.auth.device_flow.verification_uri).toBe(
      "https://staging.example.test/dev",
    );
  });

  test("surfaces include every machine-readable rel an agent needs", () => {
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    const rels = new Set(manifest.surfaces.map((s) => s.rel));
    for (const rel of [
      "agent-skills",
      "mcp",
      "mcp-server-card",
      "api-catalog",
      "event-schema",
      "audit-checks",
      "charter",
      "event-example",
      "events-rest",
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
      expect(surface.description.length).toBeGreaterThan(0);
    }
  });

  test("surface href respects siteUrl override", () => {
    const manifest = buildCapabilityManifest("https://staging.localpulse.nl");
    for (const surface of manifest.surfaces) {
      expect(surface.href.startsWith("https://staging.localpulse.nl/")).toBe(true);
    }
  });

  test("event-page href preserves URI-template braces (RFC 6570)", () => {
    // Regression: `new URL(...)` used to percent-encode `{`/`}` — which
    // turns the template into `.../events/%7Bcity%7D/e/%7Bslug%7D` and
    // breaks agents that try to substitute variables into the template.
    const manifest = buildCapabilityManifest("https://localpulse.nl");
    const eventPage = manifest.surfaces.find((s) => s.rel === "event-page");
    expect(eventPage).toBeDefined();
    expect(eventPage!.href).toBe(
      "https://localpulse.nl/events/{city}/e/{slug}",
    );
    expect(eventPage!.href).not.toContain("%7B");
    expect(eventPage!.href).not.toContain("%7D");
  });
});

describe("GET /.well-known/localpulse/index.json", () => {
  test("serves JSON 200 with the manifest body", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseManifestRoute(app);
    const res = await app.request("/.well-known/localpulse/index.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    expect(res.headers.get("Cache-Control")).toContain("max-age=");
    const body = (await res.json()) as Record<string, unknown>;
    expect(body.name).toBe("Local Pulse");
    expect(Array.isArray(body.surfaces)).toBe(true);
  });
});
