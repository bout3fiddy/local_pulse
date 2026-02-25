import { afterEach, beforeEach, describe, expect, it } from "bun:test";
import { clearEventPayloadCache, fetchSeoEventPayload, normalizePathname, resolveCanonicalRedirectPath } from "./seoApi";

const ORIGINAL_FETCH = globalThis.fetch;
const ORIGINAL_CACHE_TTL = process.env.SEO_EVENT_CACHE_TTL_SECONDS;
const ORIGINAL_CACHE_MAX = process.env.SEO_EVENT_CACHE_MAX_ENTRIES;

function restoreCacheEnv(): void {
  if (typeof ORIGINAL_CACHE_TTL === "string") {
    process.env.SEO_EVENT_CACHE_TTL_SECONDS = ORIGINAL_CACHE_TTL;
  } else {
    delete process.env.SEO_EVENT_CACHE_TTL_SECONDS;
  }
  if (typeof ORIGINAL_CACHE_MAX === "string") {
    process.env.SEO_EVENT_CACHE_MAX_ENTRIES = ORIGINAL_CACHE_MAX;
  } else {
    delete process.env.SEO_EVENT_CACHE_MAX_ENTRIES;
  }
}

function buildPayload(eventSlug: string) {
  return {
    canonical_path: `/events/e/${eventSlug}/`,
    metadata: {
      title: eventSlug,
      description: eventSlug,
      canonical_path: `/events/e/${eventSlug}/`,
      canonical_url: `https://example.com/events/e/${eventSlug}/`,
      image_url: null,
      image_alt: eventSlug,
      event_datetime_iso: null,
      event_datetime_display: null,
      venue_name: null,
      venue_address: null,
      ticket_url: null,
      performers: [],
      json_ld: null,
    },
    event_detail: {
      poster: {
        poster_id: eventSlug,
        compiled_pulse_script: null,
        poster_text: null,
        ticketing_url: null,
      },
      event: {
        title: eventSlug,
        description: null,
        event_datetime: null,
        event_page_url: null,
        location: null,
        performers: [],
      },
      venue: null,
      poster_url: null,
    },
  };
}

beforeEach(() => {
  clearEventPayloadCache();
  process.env.SEO_EVENT_CACHE_TTL_SECONDS = "60";
  process.env.SEO_EVENT_CACHE_MAX_ENTRIES = "100";
});

afterEach(() => {
  clearEventPayloadCache();
  globalThis.fetch = ORIGINAL_FETCH;
  restoreCacheEnv();
});

describe("seoApi path normalization", () => {
  it("normalizes trailing slashes and query strings", () => {
    expect(normalizePathname("/events/utrecht/e/test/")).toBe("/events/utrecht/e/test");
    expect(normalizePathname("/events/utrecht/e/test/?utm=1")).toBe("/events/utrecht/e/test");
    expect(normalizePathname("https://localpulse.nl/events/e/test/")).toBe("/events/e/test");
  });

  it("normalizes blank paths to root", () => {
    expect(normalizePathname("")).toBe("/");
    expect(normalizePathname("   ")).toBe("/");
  });
});

describe("resolveCanonicalRedirectPath", () => {
  it("returns null when request path already matches canonical", () => {
    expect(resolveCanonicalRedirectPath("/events/utrecht/e/test/", "/events/utrecht/e/test/")).toBe(
      null,
    );
    expect(resolveCanonicalRedirectPath("/events/utrecht/e/test", "/events/utrecht/e/test/")).toBe(
      null,
    );
  });

  it("returns canonical path when request path differs", () => {
    expect(
      resolveCanonicalRedirectPath(
        "/events/netherlands/e/test/",
        "/events/utrecht/e/test/",
      ),
    ).toBe("/events/utrecht/e/test/");
  });
});

describe("seoApi payload cache", () => {
  it("evicts oldest entries when cache grows past max entries", async () => {
    process.env.SEO_EVENT_CACHE_MAX_ENTRIES = "1";
    const fetchedSlugs: string[] = [];

    globalThis.fetch = (async (input: RequestInfo | URL) => {
      const url =
        typeof input === "string"
          ? new URL(input)
          : input instanceof URL
            ? input
            : new URL(input.url);
      const encodedSlug = url.pathname.split("/").pop() || "";
      const eventSlug = decodeURIComponent(encodedSlug);
      fetchedSlugs.push(eventSlug);
      return new Response(JSON.stringify(buildPayload(eventSlug)), {
        status: 200,
        headers: {
          "Content-Type": "application/json",
        },
      });
    }) as typeof globalThis.fetch;

    await fetchSeoEventPayload("event-a");
    await fetchSeoEventPayload("event-b");
    await fetchSeoEventPayload("event-a");

    expect(fetchedSlugs).toEqual(["event-a", "event-b", "event-a"]);
  });
});
