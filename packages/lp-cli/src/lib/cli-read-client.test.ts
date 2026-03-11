import { afterEach, describe, expect, it, mock } from "bun:test";

import { CliApiError } from "./api-response";
import {
  fetchCliDirectives,
  fetchCliEventDetail,
  fetchCliEventSummary,
  fetchCliInfo,
  searchCliEvents,
} from "./cli-read-client";

const ORIGINAL_FETCH = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("cli-read-client", () => {
  it("fetches CLI info over REST", async () => {
    globalThis.fetch = mock(async (input, init) => {
      expect(String(input)).toBe("https://localpulse.nl/api/cli/info");
      expect(init?.method).toBe("GET");
      return new Response(
        JSON.stringify({
          version: "v1",
          mode: "read_write",
          surface: "rest",
          ingest_directives_version: "2026-03-11",
          links: {
            onboarding_url: "https://localpulse.nl/mcp-api",
            website_url: "https://localpulse.nl/",
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(await fetchCliInfo("https://localpulse.nl")).toMatchObject({
      version: "v1",
      mode: "read_write",
      surface: "rest",
    });
  });

  it("fetches directives over REST", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe("https://localpulse.nl/api/cli/directives");
      return new Response(
        JSON.stringify({
          directives_version: "2026-03-11",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(await fetchCliDirectives("https://localpulse.nl")).toEqual({
      directives_version: "2026-03-11",
    });
  });

  it("encodes search query params", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe(
        "https://localpulse.nl/api/cli/events/search?query=amsterdam&limit=10&cursor=2&city=Amsterdam&time_intent=today&timezone=Europe%2FAmsterdam",
      );
      return new Response(
        JSON.stringify({
          results: [],
          cursor: 2,
          next_cursor: null,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(
      await searchCliEvents("https://localpulse.nl", {
        query: "amsterdam",
        city: "Amsterdam",
        time_intent: "today",
        timezone: "Europe/Amsterdam",
        limit: 10,
        cursor: 2,
      }),
    ).toEqual({
      results: [],
      cursor: 2,
      next_cursor: null,
    });
  });

  it("fetches event summary over REST", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe("https://localpulse.nl/api/cli/events/poster-1/summary");
      return new Response(
        JSON.stringify({
          poster_id: "poster-1",
          title: "Night Shift",
          event_datetime: null,
          location: null,
          venue_city: null,
          performers: [],
          frontend_url: "https://localpulse.nl/events/e/night-shift--poster-1/",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(await fetchCliEventSummary("https://localpulse.nl", "poster-1")).toMatchObject({
      poster_id: "poster-1",
      title: "Night Shift",
    });
  });

  it("fetches event detail over REST", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe(
        "https://localpulse.nl/api/cli/events/poster-1?sections=event%2Clinks",
      );
      return new Response(
        JSON.stringify({
          poster_id: "poster-1",
          frontend_url: "https://localpulse.nl/events/e/night-shift--poster-1/",
          sections: {
            event: {},
            links: {
              frontend_url: "https://localpulse.nl/events/e/night-shift--poster-1/",
              event_page_url: null,
            },
          },
          available_sections: ["event", "links"],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(
      await fetchCliEventDetail("https://localpulse.nl", "poster-1", ["event", "links"]),
    ).toMatchObject({
      poster_id: "poster-1",
      available_sections: ["event", "links"],
    });
  });

  it("surfaces REST error responses", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          detail: "Event not found",
        }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    await expect(fetchCliEventSummary("https://localpulse.nl", "missing")).rejects.toMatchObject({
      message: "Event not found",
      httpStatus: 404,
    } satisfies Partial<CliApiError>);
  });
});
