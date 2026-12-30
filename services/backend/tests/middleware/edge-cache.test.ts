import { afterAll, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import { resetSettingsForTesting } from "../../src/config/env";
import { edgeCacheHeaders } from "../../src/middleware/edge-cache";
import { purgeEdgeTags } from "../../src/services/edge-cache/purge";

const ORIGINAL_ENV = { ...process.env };

function setPurgeCredentials(on: boolean): void {
  if (on) {
    process.env.CLOUDFLARE_ZONE_ID = "zone";
    process.env.CLOUDFLARE_PURGE_TOKEN = "token";
  } else {
    delete process.env.CLOUDFLARE_ZONE_ID;
    delete process.env.CLOUDFLARE_PURGE_TOKEN;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  process.env.ENVIRONMENT = "test";
  setPurgeCredentials(true);
});
afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

async function edgeHeaders(
  path: string,
  headers: Record<string, string>,
  init: { method?: string; status?: number } = {},
): Promise<{ ttl: string | null; tag: string | null }> {
  const app = new Hono();
  app.use("*", edgeCacheHeaders());
  app.all("*", () => new Response("x", { status: init.status ?? 200, headers }));
  const res = await app.request(path, { method: init.method ?? "GET" });
  return {
    ttl: res.headers.get("Cloudflare-CDN-Cache-Control"),
    tag: res.headers.get("Cache-Tag"),
  };
}

const HTML = { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache" };
const JSON_FEED = { "Content-Type": "application/json", "Cache-Control": "public, max-age=60" };

describe("edgeCacheHeaders", () => {
  test.each([
    ["/cities/utrecht", HTML, "page", 86_400],
    ["/", { ...HTML, Vary: "Accept" }, "page,data", 86_400],
    ["/events/utrecht/e/show--1", { ...HTML, Vary: "Accept" }, "page,data", 86_400],
    ["/api/events?city=utrecht", JSON_FEED, "data", 3_600],
    ["/api/events/by-slug/x", JSON_FEED, "data", 3_600],
    ["/utrecht.json", JSON_FEED, "data", 3_600],
    ["/.well-known/localpulse/index.json", JSON_FEED, "page", 86_400],
    ["/sw.js", { "Cache-Control": "no-cache" }, "page", 86_400],
  ])("%s", async (path, headers, tag, ttl) => {
    const got = await edgeHeaders(path, headers as Record<string, string>);
    expect(got.tag).toBe(tag);
    expect(got.ttl).toStartWith(`public, max-age=${ttl},`);
  });

  test("lifetimes are minutes when nothing can purge", async () => {
    setPurgeCredentials(false);
    expect((await edgeHeaders("/cities/utrecht", HTML)).ttl).toContain("max-age=60,");
    expect((await edgeHeaders("/utrecht.json", JSON_FEED)).ttl).toContain("max-age=300,");
  });

  test("Markdown negotiated on an HTML URL is never stored", async () => {
    const got = await edgeHeaders("/", {
      "Content-Type": "text/markdown; charset=utf-8",
      "Cache-Control": "no-cache",
      Vary: "Accept",
    });
    expect(got).toEqual({ ttl: "no-store", tag: null });
  });

  test("Vary: Accept-Encoding is not negotiation", async () => {
    const got = await edgeHeaders("/llms.txt", {
      "Content-Type": "text/plain",
      "Cache-Control": "public, max-age=3600",
      Vary: "Accept-Encoding",
    });
    expect(got.tag).toBe("page");
  });

  test("errors, writes, no-store and immutable files are left alone", async () => {
    const none = { ttl: null, tag: null };
    expect(await edgeHeaders("/x", HTML, { status: 404 })).toEqual(none);
    expect(await edgeHeaders("/api/events/batch", JSON_FEED, { method: "POST" })).toEqual(none);
    expect(await edgeHeaders("/x", { "Cache-Control": "no-store" })).toEqual(none);
    expect(await edgeHeaders("/assets/a.js", { "Cache-Control": "public, immutable" })).toEqual(none);
    expect(await edgeHeaders("/health", {})).toEqual(none);
  });
});

describe("purgeEdgeTags", () => {
  test("posts the tags to the zone", async () => {
    let sent: { url: string; body: string } | null = null;
    const outcome = await purgeEdgeTags(["data"], (async (url: string, init: RequestInit) => {
      sent = { url, body: String(init.body) };
      return new Response("{}");
    }) as unknown as typeof fetch);
    expect(outcome).toEqual({ status: "purged" });
    expect(sent!).toEqual({
      url: "https://api.cloudflare.com/client/v4/zones/zone/purge_cache",
      body: '{"tags":["data"]}',
    });
  });

  test("reports failures instead of throwing", async () => {
    const denied = (async () => new Response("denied", { status: 403 })) as unknown as typeof fetch;
    expect(await purgeEdgeTags(["data"], denied)).toEqual({ status: "failed", reason: "HTTP 403 denied" });
    const offline = (async () => { throw new Error("offline"); }) as unknown as typeof fetch;
    expect(await purgeEdgeTags(["data"], offline)).toEqual({ status: "failed", reason: "offline" });
    setPurgeCredentials(false);
    expect(await purgeEdgeTags(["data"], offline)).toEqual({ status: "not_configured" });
  });
});
