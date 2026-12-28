import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import { registerLlmsTxtRoute } from "../../../src/routes/seo/llms-txt";
import { HOMEPAGE_LINK_HEADER } from "../../../src/routes/seo/spa";
import { buildHomepageHeadSnippet } from "../../../src/services/seo/head-snippet";
import { buildHomepageMarkdown } from "../../../src/services/seo/homepage-markdown";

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
    DATABASE_URL: undefined,
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
    DATABASE_URL: undefined,
  });
});

describe("GET /llms.txt", () => {
  test("serves plain-text agent guide matching the markdown homepage", async () => {
    const app = new Hono<AppEnv>();
    registerLlmsTxtRoute(app);
    const res = await app.request("/llms.txt");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/plain");
    const body = await res.text();
    expect(body).toBe(buildHomepageMarkdown("https://localpulse.nl"));
    expect(body).toContain("https://localpulse.nl/llms.txt");
    expect(body).toContain("https://localpulse.nl/catalog.json");
    expect(body).toContain("https://localpulse.nl/mcp");
    expect(body).toContain("https://localpulse.nl/.well-known/localpulse/index.json");
  });
});

describe("Homepage HTML and Link-header agent discovery", () => {
  test("HOMEPAGE_LINK_HEADER advertises /llms.txt", () => {
    expect(HOMEPAGE_LINK_HEADER).toContain(
      '</llms.txt>; rel="alternate"; type="text/plain"',
    );
  });

  test("buildHomepageHeadSnippet embeds HTML link tags for agent surfaces", () => {
    const html = buildHomepageHeadSnippet({
      siteUrl: "https://localpulse.nl",
      hankoApiUrl: null,
    });
    expect(html).toContain(
      '<link rel="alternate" type="text/plain" href="https://localpulse.nl/llms.txt"',
    );
    expect(html).toContain(
      '<link rel="alternate" type="text/markdown" href="https://localpulse.nl/"',
    );
    expect(html).toContain(
      '<link rel="agent-manifest" type="application/json" href="https://localpulse.nl/.well-known/localpulse/index.json"',
    );
    expect(html).toContain(
      '<link rel="mcp-server-card" type="application/json" href="https://localpulse.nl/.well-known/mcp/server-card.json"',
    );
    expect(html).toContain(
      '<link rel="mcp" href="https://localpulse.nl/mcp"',
    );
  });
});
