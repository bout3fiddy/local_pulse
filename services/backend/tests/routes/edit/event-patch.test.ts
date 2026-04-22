/**
 * Unit-level tests for the PATCH /api/events/{id} pipeline. We exercise
 * the pure statement builders — `buildEventsUpdateStatement`,
 * `buildPostersUpdateStatement`, `derivePatchDatetimes` — plus verify
 * that the resulting `search_blob` in-memory snapshot matches Python's
 * shape.
 *
 * Full route-level integration against Hono requires a postgres.js
 * tagged-template stub that supports `sql.begin` + `sql.unsafe`. We
 * stop at the builder boundary here; the WP-14 Dockerized integration
 * pass will cover the live HTTP contract.
 */

import { describe, expect, test } from "bun:test";

import {
  buildEventsUpdateStatement,
  buildPostersUpdateStatement,
  derivePatchDatetimes,
  EventPatchBodySchema,
  materializePatch,
} from "../../../src/routes/edit/event-patch";
import {
  applyPatches,
  buildPatches,
} from "../../../src/services/shared/search-blob/pure";

// Regression (Codex P1): invalid event_datetime strings used to be
// coerced to null in `coerceEventDatetimes`, which silently cleared
// the stored field in the PATCH path. The schema now rejects any
// input that isn't a full ISO-8601 datetime with TZ AND a valid
// calendar date / time.
describe("EventPatchBodySchema — event_datetime validation", () => {
  test("accepts well-formed ISO datetimes with TZ", () => {
    const r1 = EventPatchBodySchema.safeParse({
      event_datetime: "2026-05-01T19:00:00+02:00",
    });
    expect(r1.success).toBe(true);
    const r2 = EventPatchBodySchema.safeParse({
      event_datetime: "2026-05-01T19:00:00Z",
    });
    expect(r2.success).toBe(true);
  });

  test("rejects impossible calendar dates (e.g. Feb 30)", () => {
    const r = EventPatchBodySchema.safeParse({
      event_datetime: "2026-02-30T12:00:00Z",
    });
    expect(r.success).toBe(false);
  });

  test("rejects time overflow (24:00, :60)", () => {
    for (const v of [
      "2026-05-01T24:00:00Z",
      "2026-05-01T12:60:00Z",
      "2026-05-01T12:00:60Z",
    ]) {
      expect(EventPatchBodySchema.safeParse({ event_datetime: v }).success).toBe(false);
    }
  });

  test("rejects missing timezone", () => {
    const r = EventPatchBodySchema.safeParse({
      event_datetime: "2026-05-01T19:00:00",
    });
    expect(r.success).toBe(false);
  });

  test("validates event_datetimes array entries with the same rules", () => {
    const r = EventPatchBodySchema.safeParse({
      event_datetimes: [
        "2026-05-01T19:00:00Z",
        "2026-02-30T12:00:00Z", // impossible
      ],
    });
    expect(r.success).toBe(false);
  });
});

describe("materializePatch()", () => {
  test("drops undefined but preserves explicit null", () => {
    const out = materializePatch({
      title: "x",
      description: null,
      lineup_text: undefined,
    });
    expect(out).toEqual({ title: "x", description: null });
  });
});

describe("derivePatchDatetimes()", () => {
  test("ranges populate event_datetime + event_datetimes", () => {
    const patch: Record<string, unknown> = {
      event_datetime_ranges: [
        { start: "2026-05-01T19:00:00+02:00" },
        { start: "2026-05-02T19:00:00+02:00" },
      ],
    };
    derivePatchDatetimes(patch);
    expect(patch.event_datetime).toBe("2026-05-01T19:00:00+02:00");
    expect(patch.event_datetimes).toEqual([
      "2026-05-01T19:00:00+02:00",
      "2026-05-02T19:00:00+02:00",
    ]);
  });

  test("empty ranges set scalar + list to null/null", () => {
    const patch: Record<string, unknown> = { event_datetime_ranges: [] };
    derivePatchDatetimes(patch);
    expect(patch.event_datetime).toBeNull();
    expect(patch.event_datetimes).toBeNull();
  });

  test("list without ranges sets scalar from first element", () => {
    const patch: Record<string, unknown> = {
      event_datetimes: ["2026-06-01T18:00:00Z"],
    };
    derivePatchDatetimes(patch);
    expect(patch.event_datetime).toBe("2026-06-01T18:00:00Z");
  });
});

describe("buildEventsUpdateStatement()", () => {
  test("produces SETs for scalar, array, and JSON fields with correct casts", () => {
    const stmt = buildEventsUpdateStatement({
      title: "New",
      performers: ["A", "B"],
      event_datetime: "2026-05-01T19:00:00+02:00",
      embed_urls: [{ url: "https://open.spotify.com/x", platform: "spotify" }],
    });
    expect(stmt).not.toBeNull();
    expect(stmt!.text).toContain("title = $1");
    expect(stmt!.text).toContain("embed_urls = ");
    expect(stmt!.text).toContain("::jsonb");
    expect(stmt!.text).toContain("::timestamptz");
    // 4 columns → placeholders $1..$4, caller appends poster_id.
    expect(stmt!.params).toHaveLength(4);
  });

  test("returns null when the patch touches no event columns", () => {
    const stmt = buildEventsUpdateStatement({ ticketing_url: "https://x" });
    expect(stmt).toBeNull();
  });

  // WP-07: `performers` was previously in EVENT_ARRAY_COLS but not in
  // EventPatchSchema. The registry now exposes it on the PATCH surface;
  // this asserts the backend write stays reachable and plain (no jsonb
  // cast, no timestamptz cast).
  test("performers-only patch emits a plain array SET", () => {
    const stmt = buildEventsUpdateStatement({ performers: ["Artist A", "Artist B"] });
    expect(stmt).not.toBeNull();
    expect(stmt!.text).toBe("UPDATE events SET performers = $1 WHERE poster_id = $2");
    expect(stmt!.params).toEqual([["Artist A", "Artist B"]]);
  });

  // Regression for PR #134 finding: earlier iterations of the field
  // registry mapped `venue_name` to `events.scalar`, which produced
  // `UPDATE events SET venue_name = …` against a schema that has no
  // such column, failing the PATCH with `undefined_column`. Venue
  // data lives only in `posters.search_blob`.
  test("venue_name never becomes an events column SET (undefined_column regression)", () => {
    const stmt = buildEventsUpdateStatement({ venue_name: "Melkweg" });
    expect(stmt).toBeNull();
  });
});

describe("buildPostersUpdateStatement()", () => {
  test("title change flips the in-memory search_blob title and full_text", () => {
    // Start with a known blob, then apply the same ops the SQL layer would.
    const current = {
      title: "Old",
      description: "x",
      venue_name: "V",
      full_text: "Old x V",
    };
    const patch = { title: "New" };
    const stmt = buildPostersUpdateStatement({
      patch,
      userEmail: "u@example.com",
      posterId: "p1",
      currentBlob: current,
      currentPerformers: [],
      entities: [],
    });
    expect(stmt.text).toContain("last_edited_by = $1");
    expect(stmt.text).toContain("search_blob = jsonb_set");
    expect(stmt.text.endsWith("WHERE poster_id = $" + stmt.params.length)).toBe(
      true,
    );
    // Simulate the DB merge — the in-memory result should reflect the change.
    const merged = applyPatches(current, buildPatches(patch));
    expect(merged.title).toBe("New");
    expect(merged.full_text).toContain("New");
  });

  test("ticketing_url is written to both the posters column and search_blob", () => {
    const stmt = buildPostersUpdateStatement({
      patch: { ticketing_url: "https://tickets/new" },
      userEmail: "u@example.com",
      posterId: "p1",
      currentBlob: null,
      currentPerformers: [],
      entities: [],
    });
    expect(stmt.text).toContain("ticketing_url = $");
    expect(stmt.text).toContain("search_blob = jsonb_set");
  });

  // Regression for PR #134 finding: earlier iterations of the field
  // registry mapped `venue_city` to `posters.direct`, producing
  // `UPDATE posters SET venue_city = …` against a schema that keeps
  // venue metadata only in `posters.search_blob`. The PATCH must
  // emit exactly one column target (`venue_city` inside search_blob)
  // — not a standalone `venue_city = $N` fragment.
  test("venue_city does not emit a posters column SET (undefined_column regression)", () => {
    const stmt = buildPostersUpdateStatement({
      patch: { venue_city: "Amsterdam" },
      userEmail: "u@example.com",
      posterId: "p1",
      currentBlob: null,
      currentPerformers: [],
      entities: [],
    });
    expect(stmt.text).toContain("search_blob = jsonb_set");
    // `last_edited_by = $1` and the search_blob path params are fine;
    // what we forbid is a bare `venue_city = $N` column write.
    expect(stmt.text).not.toMatch(/\bvenue_city\s*=\s*\$\d+/);
  });
});
