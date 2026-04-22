/**
 * WP-01 regression tests for `projectEventToBlob`.
 *
 * The projection is the single source of truth for the `search_blob`
 * payload. These tests lock down:
 *   1. Every key in `FULL_TEXT_SCALAR_KEYS` + `FULL_TEXT_LIST_KEYS` is
 *      reachable through the projection.
 *   2. `artists` + `participants` are rebuilt from `performers ∪
 *      entityNames` on every call — the exact bug shape fixed in WP-01.
 *   3. The output is byte-equivalent to `build(...)` so publish and
 *      edit cannot diverge on blob shape.
 */

import { describe, expect, test } from "bun:test";

import { projectEventToBlob } from "./project";
import { build, rebuildFullText } from "./pure";

describe("projectEventToBlob()", () => {
  test("covers every full-text scalar + list key from pure.ts", () => {
    const blob = projectEventToBlob(
      {
        title: "Title",
        description: "Description paragraph joined.",
        description_paragraphs: ["First", "Second"],
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
        venue_maps_url: "https://maps.example/paradiso",
        event_type: "live",
        performers: ["Alice"],
        tags: ["jazz"],
        lineup_text: "Alice + Bob",
        ticketing_url: "https://tickets.example/jazz",
      },
      [{ name: "Bob", entity_type: "performer" }],
    );

    // scalar keys
    for (const k of [
      "title",
      "description",
      "lineup_text",
      "venue_name",
      "venue_city",
      "event_type",
      "ticketing_url",
    ]) {
      expect(blob[k]).toBeTruthy();
    }
    // list keys
    expect(blob.description_paragraphs).toEqual(["First", "Second"]);
    expect(blob.artists).toEqual(["Alice", "Bob"]);
    expect(blob.participants).toEqual(["Alice", "Bob"]);
    expect(blob.tags).toEqual(["jazz"]);

    // full_text reflects both scalar and list fields
    const expected = rebuildFullText(blob);
    expect(blob.full_text).toBe(expected);
    expect(blob.full_text).toContain("Alice + Bob"); // lineup_text
    expect(blob.full_text).toContain("First"); // description_paragraphs
    expect(blob.full_text).toContain("Bob"); // entity
  });

  test("rebuilds artists + participants from performers ∪ entityNames", () => {
    const blob = projectEventToBlob(
      {
        title: "t",
        venue_name: "v",
        performers: ["DJ A"],
      },
      [
        { name: "DJ A", entity_type: "performer" }, // dedup vs performer
        { name: "Host X", entity_type: "host" },
      ],
    );
    expect(blob.artists).toEqual(["DJ A", "Host X"]);
    expect(blob.participants).toEqual(["DJ A", "Host X"]);
  });

  test("byte-equivalent to build(...) for the same input + entities", () => {
    const input = {
      title: "Jazz Night",
      description: "A sweaty club set.",
      description_paragraphs: ["p1", "p2"],
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      event_type: "live",
      performers: ["Alice"],
      tags: ["jazz", "club"],
      lineup_text: "Alice + Bob",
      ticketing_url: "https://tickets.example/jazz",
    };
    const entities = [{ name: "Bob", entity_type: "performer" }];
    const viaProjection = projectEventToBlob(input, entities);
    const viaBuild = build({ ...input, entities });
    expect(viaProjection).toEqual(viaBuild);
  });

  test("entities default to empty list when omitted", () => {
    const blob = projectEventToBlob({
      title: "t",
      venue_name: "v",
      performers: ["P"],
    });
    expect(blob.artists).toEqual(["P"]);
    expect(blob.participants).toEqual(["P"]);
  });
});
