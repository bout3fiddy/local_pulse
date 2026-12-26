import { afterAll, beforeAll, describe, expect, it } from "bun:test";

import { CliApiError } from "./api-response";
import { fetchCatalog, fetchEventDetail, fetchEventsList } from "./cli-read-client";

let server: ReturnType<typeof Bun.serve>;
let baseUrl: string;
let lastUrl = "";

beforeAll(() => {
  server = Bun.serve({
    port: 0,
    fetch(req) {
      lastUrl = req.url;
      const url = new URL(req.url);
      if (url.pathname === "/catalog.json") {
        return Response.json({ total_events: 1, total_cities: 1, mcp_url: "https://localpulse.nl/mcp", cities: [] });
      }
      if (url.pathname === "/api/events") {
        return Response.json({ events: [], count: 0, has_more: false, offset: 0, limit: 50, next_offset: null });
      }
      if (url.pathname === "/api/events/ok-id") {
        return Response.json({
          poster: { poster_id: "ok-id", file_path: "a.jpg", status: "compiled" },
          event: { event_id: 1, title: "Show" },
          entities: [],
          poster_url: "https://images.localpulse.nl/a.jpg",
          poster_media: [],
          venue_name: null,
          venue_city: null,
          venue_maps_url: null,
        });
      }
      return Response.json({ detail: "Event not found", code: "event_not_found" }, { status: 404 });
    },
  });
  baseUrl = `http://127.0.0.1:${server.port}`;
});

afterAll(() => {
  server.stop();
});

describe("cli-read-client", () => {
  it("fetches /catalog.json", async () => {
    const catalog = await fetchCatalog(baseUrl);
    expect(catalog.total_events).toBe(1);
    expect(new URL(lastUrl).pathname).toBe("/catalog.json");
  });

  it("serializes filters onto /api/events query string", async () => {
    await fetchEventsList(baseUrl, {
      city: "amsterdam",
      kind: "concert",
      free: true,
      dateFrom: "2026-05-01",
      dateTo: "2026-05-31",
      limit: 200,
      offset: 50,
    });
    const parsed = new URL(lastUrl);
    expect(parsed.pathname).toBe("/api/events");
    expect(parsed.searchParams.get("city")).toBe("amsterdam");
    expect(parsed.searchParams.get("kind")).toBe("concert");
    expect(parsed.searchParams.get("free")).toBe("true");
    expect(parsed.searchParams.get("date_from")).toBe("2026-05-01");
    expect(parsed.searchParams.get("date_to")).toBe("2026-05-31");
    expect(parsed.searchParams.get("limit")).toBe("200");
    expect(parsed.searchParams.get("offset")).toBe("50");
  });

  it("fetches event detail and throws CliApiError on 404", async () => {
    const detail = await fetchEventDetail(baseUrl, "ok-id");
    expect(detail.event.title).toBe("Show");
    await expect(fetchEventDetail(baseUrl, "missing")).rejects.toBeInstanceOf(CliApiError);
  });
});
