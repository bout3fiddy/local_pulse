import { afterEach, describe, expect, it, mock } from "bun:test";

import { CliApiError } from "./api-response";
import {
  fetchCliInfo,
  fetchDrafts,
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
            onboarding_url: "https://localpulse.nl/dev",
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

  it("encodes upcoming time_intent in query params", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe(
        "https://localpulse.nl/api/cli/events/search?query=berlin&limit=10&cursor=0&time_intent=upcoming",
      );
      return new Response(
        JSON.stringify({ results: [], cursor: 0, next_cursor: null }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    expect(
      await searchCliEvents("https://localpulse.nl", {
        query: "berlin",
        time_intent: "upcoming",
        limit: 10,
        cursor: 0,
      }),
    ).toEqual({ results: [], cursor: 0, next_cursor: null });
  });

  it("fetches drafts with auth header", async () => {
    globalThis.fetch = mock(async (input, init) => {
      expect(String(input)).toBe("https://localpulse.nl/api/drafts");
      expect(init?.headers).toMatchObject({ authorization: "Bearer test-token" });
      return new Response(
        JSON.stringify([
          { id: "abc", status: "uploading", error_message: null, metadata: null, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const result = await fetchDrafts("https://localpulse.nl", "test-token");
    expect(result).toHaveLength(1);
    expect(result[0].status).toBe("uploading");
  });

  it("passes status filter to drafts endpoint", async () => {
    globalThis.fetch = mock(async (input) => {
      expect(String(input)).toBe("https://localpulse.nl/api/drafts?status=failed");
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    }) as typeof fetch;

    expect(await fetchDrafts("https://localpulse.nl", "test-token", "failed")).toEqual([]);
  });

  it("surfaces REST error responses", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          detail: "Search failed",
        }),
        { status: 500, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    await expect(
      searchCliEvents("https://localpulse.nl", {
        query: "test",
        limit: 10,
        cursor: 0,
      }),
    ).rejects.toMatchObject({
      message: "Search failed",
      httpStatus: 500,
    } satisfies Partial<CliApiError>);
  });
});
