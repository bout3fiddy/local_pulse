/**
 * Sitemap XML + robots structure tests.
 *
 * Exercises the pure builders — the DB-bound route is covered once the
 * coordinator wires in a real pool. Also hits `/robots.txt` end-to-end
 * because the body is intentionally byte-exact against Python and a
 * single-line drift would be a silent SEO regression.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import type { SitemapEventRow } from "../../../src/db/queries/sitemap";
import {
  buildSitemapEntries,
  buildUrlSetXml,
} from "../../../src/routes/seo/sitemap";
import { registerRobotsRoute } from "../../../src/routes/seo/robots";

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

describe("buildUrlSetXml", () => {
  test("empty set renders the XML envelope only", () => {
    const xml = buildUrlSetXml([]);
    expect(xml).toBe(
      '<?xml version="1.0" encoding="UTF-8"?>\n' +
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "</urlset>",
    );
  });

  test("single entry renders loc + lastmod", () => {
    const xml = buildUrlSetXml([
      {
        loc: "https://localpulse.nl/events/e/foo--bar/",
        lastmod: "2026-04-16T12:00:00Z",
      },
    ]);
    expect(xml).toBe(
      '<?xml version="1.0" encoding="UTF-8"?>\n' +
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "  <url>\n" +
        "    <loc>https://localpulse.nl/events/e/foo--bar/</loc>\n" +
        "    <lastmod>2026-04-16T12:00:00Z</lastmod>\n" +
        "  </url>\n" +
        "</urlset>",
    );
  });

  test("entry without lastmod omits the tag", () => {
    const xml = buildUrlSetXml([
      { loc: "https://localpulse.nl/events/e/bar/", lastmod: null },
    ]);
    expect(xml).toContain(
      "  <url>\n    <loc>https://localpulse.nl/events/e/bar/</loc>\n  </url>",
    );
    expect(xml).not.toContain("<lastmod>");
  });

  test("loc is HTML-attribute-escaped", () => {
    const xml = buildUrlSetXml([
      { loc: "https://localpulse.nl/events/e/foo?x=1&y=2", lastmod: null },
    ]);
    expect(xml).toContain(
      "<loc>https://localpulse.nl/events/e/foo?x=1&amp;y=2</loc>",
    );
  });
});

describe("buildSitemapEntries", () => {
  test("builds canonical URLs + ISO lastmod with Z suffix", () => {
    const rows: SitemapEventRow[] = [
      {
        poster_id: "abcd1234",
        search_blob: {
          title: "Summer Fest",
          venue_city: "Amsterdam",
        },
        lastmod: new Date("2026-04-16T12:00:00.000Z"),
      },
      {
        poster_id: "efgh5678",
        search_blob: { title: "Another Show" },
        lastmod: null,
      },
    ];
    const entries = buildSitemapEntries(rows, "https://localpulse.nl");
    expect(entries).toEqual([
      {
        loc: "https://localpulse.nl/events/amsterdam/e/summer-fest--abcd1234/",
        lastmod: "2026-04-16T12:00:00Z",
      },
      {
        loc: "https://localpulse.nl/events/e/another-show--efgh5678/",
        lastmod: null,
      },
    ]);
  });

  test("search_blob as raw JSON string is coerced", () => {
    const rows: SitemapEventRow[] = [
      {
        poster_id: "abcd1234",
        search_blob: JSON.stringify({
          title: "Summer Fest",
          venue_city: "Amsterdam",
        }),
        lastmod: null,
      },
    ];
    const entries = buildSitemapEntries(rows, "https://localpulse.nl");
    expect(entries[0]?.loc).toBe(
      "https://localpulse.nl/events/amsterdam/e/summer-fest--abcd1234/",
    );
  });

  test("entry count matches seeded event count (URL-unsafe titles survive)", () => {
    // Three seeded events — one normal, one with URL-unsafe chars, one
    // with non-ASCII content. All three must appear in the sitemap.
    const rows: SitemapEventRow[] = [
      {
        poster_id: "p1",
        search_blob: { title: "Normal Event", venue_city: "Amsterdam" },
        lastmod: new Date("2026-04-01T00:00:00Z"),
      },
      {
        poster_id: "p2",
        search_blob: {
          title: "Why? & How! — Art Fest",
          venue_city: "Rotterdam",
        },
        lastmod: new Date("2026-04-02T00:00:00Z"),
      },
      {
        poster_id: "p3",
        search_blob: { title: "Jazz & Brunch", venue_city: "Utrecht" },
        lastmod: new Date("2026-04-03T00:00:00Z"),
      },
    ];
    const entries = buildSitemapEntries(rows, "https://localpulse.nl");
    expect(entries).toHaveLength(3);
    // Every loc is absolute + starts with the site URL.
    for (const entry of entries) {
      expect(entry.loc.startsWith("https://localpulse.nl/")).toBe(true);
    }
    // The URL-unsafe title is normalized through `createSlug`.
    expect(entries[1]!.loc).toContain(
      "/events/rotterdam/e/why-how-art-fest--p2/",
    );
  });
});

describe("GET /robots.txt", () => {
  test("allows the agent-reachable surfaces before the broader /api/ disallow", async () => {
    const app = new Hono<AppEnv>();
    registerRobotsRoute(app);
    const res = await app.request("/robots.txt");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/plain");
    const body = await res.text();
    const expected = [
      "User-agent: *",
      "Allow: /events/",
      "Allow: /api/events",
      "Allow: /.well-known/",
      "Disallow: /api/",
      "Disallow: /admin/",
      "Disallow: /drafts/",
      "Disallow: /upload",
      "Disallow: /search",
      "Sitemap: https://localpulse.nl/sitemap.xml",
      "",
    ].join("\n");
    expect(body).toBe(expected);
    // Explicit Allow must appear before the broader Disallow: /api/ so
    // compliant crawlers honor it (RFC 9309 § 2.2.2 "most specific match").
    const allowIdx = body.indexOf("Allow: /api/events");
    const disallowIdx = body.indexOf("Disallow: /api/");
    expect(allowIdx).toBeGreaterThan(-1);
    expect(disallowIdx).toBeGreaterThan(allowIdx);
  });
});
