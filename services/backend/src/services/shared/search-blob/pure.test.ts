/**
 * Pure-function tests for `search-blob/pure.ts`. Table-driven where
 * possible — every function must stay byte-exact with Python's output
 * because the edit PATCH path reuses the same JSONB column the publish
 * path writes.
 *
 * Python reference:
 *   - `src/local_pulse/public_runtime/services/search_blob_service.py`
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
} from "./pure";

describe("build()", () => {
  test("fresh blob carries title + venue + computed full_text", () => {
    const blob = build({
      title: "Summer Fest",
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      description: "A night of music.",
      performers: ["Band A", "DJ B"],
      tags: ["indie", "electronic"],
    });
    expect(blob.title).toBe("Summer Fest");
    expect(blob.venue_name).toBe("Paradiso");
    expect(blob.venue_city).toBe("Amsterdam");
    expect(blob.artists).toEqual(["Band A", "DJ B"]);
    expect(blob.participants).toEqual(["Band A", "DJ B"]);
    expect(blob.tags).toEqual(["indie", "electronic"]);
    expect(blob.full_text).toContain("Summer Fest");
    expect(blob.full_text).toContain("Paradiso");
    expect(blob.full_text).toContain("Band A");
    expect(blob.full_text).toContain("indie");
  });

  test("entities extend artists + participants, deduping against performers", () => {
    const blob = build({
      title: "t",
      venue_name: "v",
      performers: ["DJ A"],
      entities: [
        { name: "DJ A", entity_type: "performer" }, // dedup
        { name: "Host X", entity_type: "host" },
        { name: "", entity_type: "ignored" }, // empty → skip
      ],
    });
    expect(blob.artists).toEqual(["DJ A", "Host X"]);
    expect(blob.participants).toEqual(["DJ A", "Host X"]);
  });

  test("event_datetime defaults from first event_datetimes entry", () => {
    const blob = build({
      title: "t",
      venue_name: "v",
      event_datetimes: [
        "2026-05-01T20:00:00+02:00",
        "2026-05-02T20:00:00+02:00",
      ],
    });
    expect(blob.event_datetime).toBe("2026-05-01T20:00:00+02:00");
    expect(blob.event_datetimes).toEqual([
      "2026-05-01T20:00:00+02:00",
      "2026-05-02T20:00:00+02:00",
    ]);
  });

  test("flags coerce truthy/undefined inputs to booleans", () => {
    const blob = build({
      title: "t",
      venue_name: "v",
      is_cancelled: true,
      is_postponed: false,
      // is_sold_out omitted → Boolean(undefined) → false
    });
    expect(blob.is_cancelled).toBe(true);
    expect(blob.is_postponed).toBe(false);
    expect(blob.is_sold_out).toBe(false);
  });
});

describe("patch() / applyPatches()", () => {
  test("patching title rewrites title + full_text", () => {
    const current = build({
      title: "Old Title",
      venue_name: "Paradiso",
    });
    const next = patch(current, { title: "New Title" });
    expect(next.title).toBe("New Title");
    expect(next.full_text).toContain("New Title");
    expect(next.full_text).not.toContain("Old Title");
  });

  test("multiple fields patched in one call", () => {
    const current = build({
      title: "T",
      venue_name: "V",
      tags: ["a"],
    });
    const next = patch(current, {
      venue_city: "Rotterdam",
      tags: ["b", "c"],
      is_sold_out: true,
    });
    expect(next.venue_city).toBe("Rotterdam");
    expect(next.tags).toEqual(["b", "c"]);
    expect(next.is_sold_out).toBe(true);
  });

  test("applyPatches keeps caller-decoded types intact", () => {
    const ops = [{ key: "tags", jsonValue: '["x"]' }];
    const next = applyPatches({ title: "t", venue_name: "v" }, ops);
    expect(next.tags).toEqual(["x"]);
    // full_text is regenerated.
    expect(typeof next.full_text).toBe("string");
  });
});

describe("buildPatches()", () => {
  test("pricing null → serialized explicit null", () => {
    const ops = buildPatches({ pricing: null });
    const op = ops.find((o) => o.key === "pricing");
    expect(op).toBeDefined();
    expect(op!.jsonValue).toBe("null");
  });

  test("event_datetimes drives the matching event_datetime", () => {
    const ops = buildPatches({
      event_datetimes: ["2026-05-01T20:00:00+02:00"],
    });
    const ed = ops.find((o) => o.key === "event_datetime");
    const eds = ops.find((o) => o.key === "event_datetimes");
    expect(ed!.jsonValue).toBe('"2026-05-01T20:00:00+02:00"');
    expect(eds!.jsonValue).toBe('["2026-05-01T20:00:00+02:00"]');
  });

  test("flags serialize to JSON booleans", () => {
    const ops = buildPatches({
      is_cancelled: true,
      is_sold_out: false,
    });
    const c = ops.find((o) => o.key === "is_cancelled");
    const s = ops.find((o) => o.key === "is_sold_out");
    expect(c!.jsonValue).toBe("true");
    expect(s!.jsonValue).toBe("false");
  });

  test("string mapping applied last — respects custom mapping", () => {
    const ops = buildPatches(
      { title: "hello" },
      { ...DEFAULT_BLOB_STR_MAPPING, title: "blob_title" },
    );
    const op = ops.find((o) => o.key === "blob_title");
    expect(op).toBeDefined();
    expect(op!.jsonValue).toBe('"hello"');
  });
});

describe("rebuildFullText()", () => {
  test("scalars followed by lists, empty values skipped", () => {
    const text = rebuildFullText({
      title: "Title",
      description: "",
      venue_name: "  V  ",
      artists: ["A", "", "B"],
      tags: ["x"],
    });
    expect(text).toBe("Title V A B x");
  });
});

describe("coerceEventDatetimes()", () => {
  test("converts ISO strings to Date instances", () => {
    const out = coerceEventDatetimes({
      event_datetime: "2026-05-01T20:00:00Z",
      event_datetimes: ["2026-05-01T20:00:00Z", "2026-05-02T20:00:00Z"],
    });
    expect(out.event_datetime).toBeInstanceOf(Date);
    expect(Array.isArray(out.event_datetimes)).toBe(true);
    expect((out.event_datetimes as readonly unknown[]).length).toBe(2);
  });

  test("invalid ISO becomes null", () => {
    const out = coerceEventDatetimes({
      event_datetime: "not-a-date",
      event_datetimes: null,
    });
    expect(out.event_datetime).toBeNull();
  });
});

describe("rebuildEntitySearchFields()", () => {
  test("performers come first, entities appended, dedup on name", () => {
    const next = rebuildEntitySearchFields({
      blob: { title: "t", venue_name: "v" },
      basePerformers: ["DJ A", "DJ A", "Band B"],
      entities: [
        { name: "DJ A", entity_type: "performer" },
        { name: "Host X", entity_type: "host" },
      ],
    });
    expect(next.artists).toEqual(["DJ A", "Band B", "Host X"]);
    expect(next.participants).toEqual(["DJ A", "Band B", "Host X"]);
    expect(next.full_text).toContain("DJ A");
    expect(next.full_text).toContain("Host X");
  });
});

describe("parseSearchBlob()", () => {
  test("passes through object input", () => {
    expect(parseSearchBlob({ title: "t" })).toEqual({ title: "t" });
  });

  test("parses stringified JSON object", () => {
    expect(parseSearchBlob('{"title":"t"}')).toEqual({ title: "t" });
  });

  test("rejects non-object JSON and plain strings", () => {
    expect(parseSearchBlob("[1,2,3]")).toBeNull();
    expect(parseSearchBlob("not-json")).toBeNull();
    expect(parseSearchBlob(null)).toBeNull();
  });
});

describe("build() ↔ patch() equivalence", () => {
  test("patching a fresh blob produces same full_text as rebuilding from scratch", () => {
    const base = build({
      title: "Base",
      venue_name: "V",
      description: "Old Desc",
      tags: ["a"],
    });
    const patched = patch(base, { description: "New Desc" });
    const fromScratch = build({
      title: "Base",
      venue_name: "V",
      description: "New Desc",
      tags: ["a"],
    });
    expect(patched.full_text).toBe(fromScratch.full_text);
  });
});
