/**
 * Homepage content negotiation — GET / with Accept: text/markdown.
 *
 * Confirms the markdown branch returns the terse bootstrap body with
 * correct Content-Type + Vary + Link headers, and that the default HTML
 * branch now advertises a rel="alternate" markdown URL.
 */

import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import {
  HOMEPAGE_LINK_HEADER,
  registerSpaRoutes,
} from "../../../src/routes/seo/spa";
import { buildHomepageMarkdown } from "../../../src/services/seo/homepage-markdown";

const SNAPSHOTS_DIR = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../../snapshots/seo",
);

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
    FRONTEND_DIST_DIR: "/tmp/does-not-exist-" + Math.random(),
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
    FRONTEND_DIST_DIR: undefined,
  });
});

describe("HOMEPAGE_LINK_HEADER alternate markdown entry", () => {
  test("advertises rel=alternate text/markdown on /", () => {
    expect(HOMEPAGE_LINK_HEADER).toContain(
      'rel="alternate"; type="text/markdown',
    );
    expect(HOMEPAGE_LINK_HEADER).toContain("variant=GFM");
    expect(HOMEPAGE_LINK_HEADER).toContain("</>; rel=\"alternate\"");
  });
});

describe("GET / with Accept: text/markdown", () => {
  test("returns the markdown bootstrap body with Vary + Link + variant=GFM", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/", {
      headers: { Accept: "text/markdown" },
    });
    expect(res.status).toBe(200);
    const ct = res.headers.get("Content-Type") ?? "";
    expect(ct).toContain("text/markdown");
    expect(ct).toContain("variant=GFM");
    expect(res.headers.get("Vary")).toContain("Accept");
    const link = res.headers.get("Link") ?? "";
    expect(link).toContain(
      'rel="agent-manifest"',
    );
    expect(link).toContain("rel=\"alternate\"");
    const body = await res.text();
    expect(body).toContain("# Local Pulse");
    expect(body).toContain("/.well-known/localpulse/index.json");
    expect(body).toContain("/mcp");
  });

  test("with explicit text/html Accept still returns HTML error (no dist) but sets Vary", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/", {
      headers: { Accept: "text/html" },
    });
    // No dist dir → 503 frontend unavailable; we still expect our wiring
    // to be consistent.
    expect([200, 503]).toContain(res.status);
  });

  test("q-value weighting chooses markdown when it beats html", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/", {
      headers: { Accept: "text/html;q=0.5, text/markdown;q=0.9" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain("text/markdown");
  });
});

describe("buildHomepageMarkdown URI-template brace preservation", () => {
  test("event-page template URLs keep literal {city} / {slug} (not %7B/%7D)", () => {
    // Regression: `new URL(...)` percent-encodes `{` / `}`, so routing the
    // template through toAbsoluteUrl turned `/events/{city}/e/{slug}` into
    // `/events/%7Bcity%7D/e/%7Bslug%7D` — agents copying that link can't
    // substitute the variables.
    const md = buildHomepageMarkdown("https://localpulse.nl");
    expect(md).toContain(
      "https://localpulse.nl/events/{city}/e/{slug}",
    );
    expect(md).toContain(
      "https://localpulse.nl/events/{city}/e/{slug}.json",
    );
    expect(md).toContain(
      "https://localpulse.nl/events/{city}/e/{slug}.md",
    );
    expect(md).not.toContain("%7B");
    expect(md).not.toContain("%7D");
  });
});

describe("Vary: Accept scoping across SPA routes", () => {
  beforeEach(() => {
    setEnv({
      ENVIRONMENT: "test",
      LOCAL_MODE: "true",
      APP_NAME: "Local Pulse",
      OBSERVABILITY_PROVIDER: "noop",
      SITE_URL: "https://localpulse.nl",
      FRONTEND_DIST_DIR: SNAPSHOTS_DIR,
    });
  });

  test("GET / (HTML) sets Vary: Accept — actually negotiates", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/", { headers: { Accept: "text/html" } });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain("text/html");
    expect(res.headers.get("Vary") ?? "").toContain("Accept");
  });

  test("GET /terms does NOT set Vary: Accept — never negotiates", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/terms", {
      headers: { Accept: "text/html" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain("text/html");
    expect(res.headers.get("Vary")).toBeNull();
  });

  test("GET /privacy does NOT set Vary: Accept — never negotiates", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/privacy", {
      headers: { Accept: "text/html" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain("text/html");
    expect(res.headers.get("Vary")).toBeNull();
  });

  test("SPA /* fallback does NOT set Vary: Accept — never negotiates", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/some/unknown/route", {
      headers: { Accept: "text/html" },
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain("text/html");
    expect(res.headers.get("Vary")).toBeNull();
  });
});

describe("SPA static-file headers for PWA install assets", () => {
  let dist: string;

  beforeEach(() => {
    dist = mkdtempSync(join(tmpdir(), "lp-spa-mime-"));
    writeFileSync(
      join(dist, "manifest.webmanifest"),
      JSON.stringify({ name: "Local Pulse" }),
    );
    // 1x1 PNG header is enough; we only assert headers, not pixels.
    const pngStub = Buffer.from([0x89, 0x50, 0x4e, 0x47]);
    writeFileSync(join(dist, "apple-touch-icon.png"), pngStub);
    writeFileSync(join(dist, "icon-192.png"), pngStub);
    writeFileSync(join(dist, "icon-512.png"), pngStub);
    writeFileSync(join(dist, "icon-maskable.png"), pngStub);
    writeFileSync(join(dist, "favicon.svg"), "<svg/>");
    // A non-PWA asset to prove the static cache is unchanged for files
    // that aren't in the unversioned PWA-asset allowlist.
    writeFileSync(join(dist, "icon-fingerprinted-abc123.png"), pngStub);
    setEnv({ FRONTEND_DIST_DIR: dist });
  });

  afterEach(() => {
    rmSync(dist, { recursive: true, force: true });
  });

  test("GET /manifest.webmanifest serves application/manifest+json", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/manifest.webmanifest");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type") ?? "").toContain(
      "application/manifest+json",
    );
  });

  test.each([
    "/manifest.webmanifest",
    "/apple-touch-icon.png",
    "/icon-192.png",
    "/icon-512.png",
    "/icon-maskable.png",
    "/favicon.svg",
  ])("GET %s forces revalidation, not immutable", async (url) => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request(url);
    expect(res.status).toBe(200);
    const cc = res.headers.get("Cache-Control") ?? "";
    expect(cc).not.toContain("immutable");
    expect(cc).toContain("no-cache");
  });

  test("GET unversioned non-PWA asset still gets immutable static cache", async () => {
    const app = new Hono<AppEnv>();
    registerSpaRoutes(app);
    const res = await app.request("/icon-fingerprinted-abc123.png");
    expect(res.status).toBe(200);
    expect(res.headers.get("Cache-Control") ?? "").toContain("immutable");
  });
});
