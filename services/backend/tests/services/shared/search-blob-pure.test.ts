/**
 * Pure `search_blob` helper tests. The pure module is the only file the
 * edit route and the publish route (WP-10) both depend on, so the
 * fidelity of these behaviors is load-bearing.
 *
 * Each test covers one facet of the Python semantics:
 *   - build() emits the full blob shape from a canonical draft.
 *   - patch() is idempotent when given the same deltas twice.
 *   - patch() preserves non-patched keys.
 *   - buildPatches() generates pricing / tags / datetime ops in the
 *     correct shape.
 *   - applyPatches() final full_text op is always present.
 *   - rebuildFullText() concatenates scalars then lists.
 *   - coerceEventDatetimes() converts ISO strings to Date objects.
 *   - rebuildEntitySearchFields() deduplicates against base performers.
 *   - rebuildEntitySearchFields() preserves entity ordering from DB.
 *   - parseSearchBlob() tolerates dicts and JSON strings.
 *   - build() normalizes empty performers / description paragraphs.
 */

import { describe, expect, test } from "bun:test";

import {
  applyPatches,
  build,
  buildPatches,
  coerceEventDatetimes,
  DEFAULT_BLOB_STR_MAPPING,
  parseSearchBlob,
  patch,
  rebuildEntitySearchFields,
  rebuildFullText,
} from "../../../src/services/shared/search-blob/pure";

const SAMPLE_DRAFT = {
  title: "Jazz Night",
  description: "A sweaty club set.",
  description_paragraphs: ["First para", "", "Second para"],
  venue_name: "Paradiso",
  venue_city: "Amsterdam",
  event_type: "live",
  performers: ["Alice", "Bob"],
  tags: ["jazz", "club"],
  lineup_text: "Alice + Bob",
  ticketing_url: "https://tickets.example/jazz",
  pricing: { currency: "EUR", amount: 20 },
  event_datetime: "2026-05-01T19:00:00+02:00",
  event_datetimes: ["2026-05-01T19:00:00+02:00"],
  event_datetime_ranges: [
    { start: "2026-05-01T19:00:00+02:00", stop: "2026-05-01T23:00:00+02:00" },
  ],
  embed_urls: [{ url: "https://open.spotify.com/track/x", platform: "spotify" }],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
  entities: [{ name: "Charlie", entity_type: "venue_host" }],
};

describe("build()", () => {
  test("emits the full blob shape from a canonical draft", () => {
    const blob = build(SAMPLE_DRAFT);
    expect(blob.title).toBe("Jazz Night");
    expect(blob.venue_name).toBe("Paradiso");
    expect(blob.tags).toEqual(["jazz", "club"]);
    expect(blob.description_paragraphs).toEqual(["First para", "Second para"]);
    expect(blob.artists).toEqual(["Alice", "Bob", "Charlie"]);
    expect(blob.participants).toEqual(["Alice", "Bob", "Charlie"]);
    expect(blob.event_datetime).toBeString();
    expect(blob.event_datetimes).toHaveLength(1);
    expect(blob.full_text).toBeString();
  });

  test("empty performers + empty description paragraphs → empty arrays", () => {
    const blob = build({
      title: "Quiet Night",
      venue_name: "Kitchen",
      performers: [],
      description_paragraphs: [],
    });
    expect(blob.artists).toEqual([]);
    expect(blob.participants).toEqual([]);
    expect(blob.description_paragraphs).toEqual([]);
    expect(blob.tags).toEqual([]);
  });

  test("derives event_datetime from list when scalar missing", () => {
    const blob = build({
      title: "Show",
      venue_name: "Stage",
      event_datetimes: ["2026-07-10T18:00:00Z", "2026-07-11T18:00:00Z"],
    });
    // toIso preserves string form; only Date inputs get .toISOString applied.
    expect(blob.event_datetime).toBe("2026-07-10T18:00:00Z");
    expect(blob.event_datetimes).toEqual([
      "2026-07-10T18:00:00Z",
      "2026-07-11T18:00:00Z",
    ]);
  });

  test("Date inputs are ISO-normalized on the way out", () => {
    const d1 = new Date("2026-07-10T18:00:00Z");
    const d2 = new Date("2026-07-11T18:00:00Z");
    const blob = build({
      title: "Show",
      venue_name: "Stage",
      event_datetimes: [d1, d2],
    });
    expect(blob.event_datetime).toBe("2026-07-10T18:00:00.000Z");
    expect(blob.event_datetimes).toEqual([
      "2026-07-10T18:00:00.000Z",
      "2026-07-11T18:00:00.000Z",
    ]);
  });
});

describe("rebuildFullText()", () => {
  test("concatenates scalars then list fields", () => {
    const blob = build(SAMPLE_DRAFT);
    const text = rebuildFullText(blob);
    expect(text).toContain("Jazz Night");
    expect(text).toContain("A sweaty club set.");
    expect(text).toContain("Paradiso");
    expect(text).toContain("jazz");
    expect(text).toContain("Alice");
    expect(text).toContain("Bob");
    expect(text).toContain("Charlie");
  });

  test("skips missing / empty fields without inserting whitespace", () => {
    const text = rebuildFullText({ title: "Solo", description: "" });
    expect(text).toBe("Solo");
  });
});

describe("buildPatches()", () => {
  test("emits pricing + tags + datetime + flag ops in the right shape", () => {
    const ops = buildPatches({
      title: "New Title",
      pricing: { currency: "EUR", amount: 25 },
      tags: ["electronic"],
      event_datetime: "2026-08-01T21:00:00+02:00",
      is_cancelled: true,
    });
    const byKey = new Map(ops.map((op) => [op.key, op.jsonValue]));
    expect(byKey.get("title")).toBe(JSON.stringify("New Title"));
    expect(byKey.get("pricing")).toBe(
      JSON.stringify({ currency: "EUR", amount: 25 }),
    );
    expect(byKey.get("tags")).toBe(JSON.stringify(["electronic"]));
    expect(byKey.get("event_datetime")).toBe(
      JSON.stringify("2026-08-01T21:00:00+02:00"),
    );
    expect(byKey.get("event_datetimes")).toBe(
      JSON.stringify(["2026-08-01T21:00:00+02:00"]),
    );
    expect(byKey.get("is_cancelled")).toBe("true");
  });

  test("respects the string-blob mapping argument", () => {
    const ops = buildPatches(
      { title: "X" },
      { title: "title" }, // only title is mapped
    );
    expect(ops.some((o) => o.key === "title")).toBe(true);
  });

  test("uses DEFAULT_BLOB_STR_MAPPING to include venue_city + event_type", () => {
    const ops = buildPatches({
      venue_city: "Rotterdam",
      event_type: "DJ set",
    });
    const keys = ops.map((o) => o.key);
    expect(keys).toContain("venue_city");
    expect(keys).toContain("event_type");
    expect(DEFAULT_BLOB_STR_MAPPING.venue_city).toBe("venue_city");
  });
});

describe("applyPatches()", () => {
  test("preserves non-patched fields and rebuilds full_text", () => {
    const base = build(SAMPLE_DRAFT);
    const next = applyPatches(base, buildPatches({ title: "Renamed" }));
    expect(next.title).toBe("Renamed");
    expect(next.venue_name).toBe("Paradiso");
    expect(next.full_text).toContain("Renamed");
    expect(next.full_text).not.toContain("Jazz Night");
  });
});

describe("patch()", () => {
  test("idempotent under repeated application with the same deltas", () => {
    const base = build(SAMPLE_DRAFT);
    const deltas = { title: "Updated", venue_city: "Rotterdam" };
    const once = patch(base, deltas);
    const twice = patch(once, deltas);
    expect(once).toEqual(twice);
  });

  test("null-clears a field when explicitly set to null", () => {
    const base = build(SAMPLE_DRAFT);
    const next = patch(base, { ticketing_url: null });
    expect(next.ticketing_url).toBeNull();
  });
});

describe("coerceEventDatetimes()", () => {
  test("ISO strings become Date instances", () => {
    const out = coerceEventDatetimes({
      event_datetime: "2026-07-10T18:00:00Z",
      event_datetimes: ["2026-07-10T18:00:00Z", "2026-07-11T18:00:00Z"],
    });
    expect(out.event_datetime).toBeInstanceOf(Date);
    expect(Array.isArray(out.event_datetimes)).toBe(true);
    for (const d of out.event_datetimes ?? []) {
      expect(d).toBeInstanceOf(Date);
    }
  });
});

describe("rebuildEntitySearchFields()", () => {
  test("prefers base performers, then entities, dedupes by name", () => {
    const blob = build({ title: "t", venue_name: "v", performers: ["Alice"] });
    const next = rebuildEntitySearchFields({
      blob,
      basePerformers: ["Alice"],
      entities: [
        { name: "Alice", entity_type: "artist" }, // duplicate — skipped
        { name: "Bob", entity_type: "artist" },
        { name: "Charlie", entity_type: "venue_host" },
      ],
    });
    expect(next.artists).toEqual(["Alice", "Bob", "Charlie"]);
    expect(next.participants).toEqual(["Alice", "Bob", "Charlie"]);
    expect(next.full_text).toContain("Charlie");
  });

  test("handles empty performers + empty entities", () => {
    const blob = build({ title: "t", venue_name: "v" });
    const next = rebuildEntitySearchFields({
      blob,
      basePerformers: [],
      entities: [],
    });
    expect(next.artists).toEqual([]);
    expect(next.participants).toEqual([]);
  });
});

describe("parseSearchBlob()", () => {
  test("accepts plain objects", () => {
    expect(parseSearchBlob({ title: "x" })).toEqual({ title: "x" });
  });
  test("accepts JSON-encoded strings", () => {
    expect(parseSearchBlob('{"title":"x"}')).toEqual({ title: "x" });
  });
  test("returns null for arrays, scalars, and invalid JSON", () => {
    expect(parseSearchBlob(null)).toBeNull();
    expect(parseSearchBlob([])).toBeNull();
    expect(parseSearchBlob("not json")).toBeNull();
    expect(parseSearchBlob(42)).toBeNull();
  });
});
