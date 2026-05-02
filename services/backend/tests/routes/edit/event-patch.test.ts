/**
 * Unit-level tests for the PATCH /api/events/{id} pipeline. We exercise
 * the pure statement builders — `buildEventsUpdateStatement`,
 * `buildPostersUpdateStatement`, `derivePatchDatetimes` — plus verify
 * that the resulting `search_blob` in-memory snapshot matches Python's
 * shape.
 *
 * Full route-level integration against Hono requires a postgres.js
 * tagged-template stub that supports `sql.begin` + `sql.unsafe`. We
 * stop at the builder boundary here; a separate Dockerized integration
 * pass covers the live HTTP contract.
 */

import { describe, expect, test } from "bun:test";

import {
  buildEventsUpdateStatement,
  buildPostersUpdateStatement,
  classifyEventPatchError,
  derivePatchDatetimes,
  EventPatchBodySchema,
  materializePatch,
} from "../../../src/routes/edit/event-patch";
import {
  applyPatches,
  buildPatches,
} from "../../../src/services/shared/search-blob/pure";

// Regression: invalid event_datetime strings must be rejected by the
// schema rather than coerced to null in `coerceEventDatetimes` — that
// path silently clears the stored field on PATCH. Only full ISO-8601
// datetimes with TZ AND a valid calendar date / time are accepted.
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

  // The registry exposes `performers` on the PATCH surface; assert
  // the backend write stays reachable and plain (no jsonb cast, no
  // timestamptz cast).
  test("performers-only patch emits a plain array SET", () => {
    const stmt = buildEventsUpdateStatement({ performers: ["Artist A", "Artist B"] });
    expect(stmt).not.toBeNull();
    expect(stmt!.text).toBe("UPDATE events SET performers = $1 WHERE poster_id = $2");
    expect(stmt!.params).toEqual([["Artist A", "Artist B"]]);
  });

  // Regression: the field registry must not map `venue_name` to
  // `events.scalar`. `events` has no `venue_name` column — that
  // mapping produces `UPDATE events SET venue_name = …` and fails
  // the PATCH with `undefined_column`. Venue data lives only in
  // `posters.search_blob`.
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

  // Regression: the field registry must not map `venue_city` to
  // `posters.direct`. The `posters` table keeps venue metadata only
  // in `search_blob`, so `UPDATE posters SET venue_city = …` fails
  // with `undefined_column`. The PATCH must emit exactly one column
  // target (`venue_city` inside search_blob) — not a standalone
  // `venue_city = $N` fragment.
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

// Map pg constraint codes (23xxx integrity, 22xxx datetime) to a 422
// envelope with `code: constraint_violation` so workers fix the input
// instead of retrying a permanent failure. Connection-class errors
// stay 500 + retry.
describe("classifyEventPatchError()", () => {
  type Capture = { body: unknown; status: number };
  function makeContext(): {
    captured: () => Capture | null;
    c: import("hono").Context;
  } {
    const state: { value: Capture | null } = { value: null };
    const c = {
      json(body: unknown, status: number) {
        state.value = { body, status };
        return new Response(JSON.stringify(body), { status });
      },
    } as unknown as import("hono").Context;
    return { captured: () => state.value, c };
  }

  test("maps a pg check_violation (23514) to 422 with constraint_violation", () => {
    const ctx = makeContext();
    const res = classifyEventPatchError(
      ctx.c,
      Object.assign(new Error("violates check constraint"), {
        code: "23514",
        constraint: "events_event_datetime_ranges_check",
      }),
      "poster-1",
    );
    expect(res.status).toBe(422);
    const body = ctx.captured()?.body as {
      code: string;
      validation_issues: Array<{ field: string; type: string }>;
    };
    expect(body.code).toBe("constraint_violation");
    expect(body.validation_issues[0]?.type).toBe("23514");
    // Trims `events_` and `_check` so workers see the field, not the index.
    expect(body.validation_issues[0]?.field).toBe("event_datetime_ranges");
  });

  test("maps a pg unique_violation (23505) to 422 with constraint_violation", () => {
    const ctx = makeContext();
    const res = classifyEventPatchError(
      ctx.c,
      Object.assign(new Error("duplicate key"), {
        code: "23505",
        constraint: "events_pkey",
      }),
      "poster-1",
    );
    expect(res.status).toBe(422);
  });

  test("falls back to 500 retry envelope for non-pg / connection-class errors", () => {
    const ctx = makeContext();
    const res = classifyEventPatchError(
      ctx.c,
      new Error("ECONNREFUSED"),
      "poster-1",
    );
    expect(res.status).toBe(500);
    const body = ctx.captured()?.body as { code?: string; detail: string };
    expect(body.code).toBeUndefined();
    expect(body.detail).toMatch(/transient/i);
  });
});
