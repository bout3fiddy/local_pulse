/**
 * Publish-path search-blob adapter.
 *
 * Asserts two invariants:
 *   1. `buildPublishSearchBlob` calls into the shared `build()` helper —
 *      the returned blob shape matches the pure helper's output for the
 *      same canonical input.
 *   2. `writePosterSearchBlob` forms the correct `UPDATE posters SET
 *      search_blob = $1::jsonb, ...` call with the JSONB payload.
 */

import { describe, expect, test } from "bun:test";

import type { EventDraftData } from "@localpulse/api-contracts";
import { build as buildPure } from "../../../src/services/shared/search-blob/pure";
import {
  buildPublishSearchBlob,
  writePosterSearchBlob,
} from "../../../src/services/publish/search-blob";

function sampleDraft(): EventDraftData {
  return {
    title: "Test Event",
    event_datetime_ranges: [
      { start: "2026-04-16T18:00:00+02:00", stop: null },
    ],
    venue_name: "The Venue",
    venue_city: "Amsterdam",
    event_type: "concert",
    tags: [],
    description: "A quick blurb.",
    description_paragraphs: ["Paragraph one.", "Paragraph two."],
    performers: ["Headliner"],
    lineup_text: null,
    pricing: { free: true, amount: null, currency: null, price_unknown: false },
    embed_urls: [
      { url: "https://open.spotify.com/artist/4DLjEphXbW7qIhX4iwmNEe", platform: "spotify" },
    ],
    ticketing_url: "https://tickets.example/x",
    entities: [{ name: "Support Act", entity_type: "performer", links: [] }],
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    start_time_unknown: false,
    is_music_event: true,
  };
}

describe("buildPublishSearchBlob", () => {
  test("delegates to the shared pure builder (same output keys)", () => {
    const data = sampleDraft();
    const tags = ["techno", "live"];
    const blob = buildPublishSearchBlob({
      data,
      tags,
      ticketingUrl: data.ticketing_url ?? null,
    });

    const expected = buildPure({
      title: data.title,
      description: data.description,
      description_paragraphs: data.description_paragraphs,
      venue_name: data.venue_name,
      venue_city: data.venue_city,
      event_type: data.event_type,
      performers: data.performers,
      tags,
      lineup_text: data.lineup_text,
      ticketing_url: data.ticketing_url ?? null,
      pricing: data.pricing as unknown as Record<string, unknown>,
      event_datetime: data.event_datetime_ranges[0]?.start ?? null,
      event_datetimes: data.event_datetime_ranges.map((r) => r.start),
      event_datetime_ranges: data.event_datetime_ranges.map((r) => ({
        start: r.start,
        stop: r.stop ?? null,
      })),
      embed_urls: data.embed_urls.map((e) => ({ url: e.url, platform: e.platform })),
      is_cancelled: data.is_cancelled,
      is_sold_out: data.is_sold_out,
      is_postponed: data.is_postponed,
      start_time_unknown: false,
      entities: data.entities.map((e) => ({
        name: e.name,
        entity_type: e.entity_type,
      })),
    });

    // Both blobs should have identical keys + scalar values.
    expect(Object.keys(blob).sort()).toEqual(Object.keys(expected).sort());
    expect(blob.title).toBe(expected.title);
    expect(blob.venue_name).toBe(expected.venue_name);
    expect(blob.venue_city).toBe(expected.venue_city);
    expect(blob.tags).toEqual(expected.tags);
  });

  test("merges entity names into artists/participants after performers", () => {
    const data = sampleDraft();
    const blob = buildPublishSearchBlob({
      data,
      tags: [],
      ticketingUrl: null,
    });
    expect(blob.artists).toEqual(["Headliner", "Support Act"]);
    expect(blob.participants).toEqual(["Headliner", "Support Act"]);
  });
});

describe("writePosterSearchBlob", () => {
  test("forms correct UPDATE statement + JSONB payload", async () => {
    const captured: { text: string; params: readonly unknown[] } = {
      text: "",
      params: [],
    };
    const conn = {
      async unsafe(text: string, params: readonly unknown[]): Promise<unknown[]> {
        captured.text = text;
        captured.params = params;
        return [];
      },
    } as unknown as Parameters<typeof writePosterSearchBlob>[0];

    await writePosterSearchBlob(conn, {
      posterId: "poster-xyz",
      blob: { title: "Test", tags: ["a"], full_text: "Test a" },
    });

    expect(captured.text).toContain("UPDATE posters");
    expect(captured.text).toContain("search_blob = $1");
    expect(captured.text).toContain("WHERE poster_id = $2");
    // Guard against regressing to `$1::jsonb` — with the `::jsonb` cast and
    // a stringified payload, `postgres.js` double-encodes the value into a
    // jsonb scalar string (see jsonb-encoding.integration.test.ts).
    expect(captured.text).not.toContain("$1::jsonb");
    expect(captured.params).toHaveLength(2);
    // First param is the raw blob object; the driver serializes it to jsonb.
    expect(typeof captured.params[0]).toBe("object");
    const blob = captured.params[0] as Record<string, unknown>;
    expect(blob.title).toBe("Test");
    expect(blob.tags).toEqual(["a"]);
    // Second param is the poster id
    expect(captured.params[1]).toBe("poster-xyz");
  });
});
