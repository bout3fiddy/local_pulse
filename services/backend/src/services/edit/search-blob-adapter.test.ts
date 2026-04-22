/**
 * WP-01 regression tests for `buildSearchBlobUpdate`.
 *
 * The PATCH path must produce a post-update `search_blob` that is
 * byte-equivalent to what the publish path would produce for the same
 * final state. Prior to WP-01 the edit path used a hand-rolled
 * `DEFAULT_BLOB_STR_MAPPING` that omitted `lineup_text`,
 * `description_paragraphs`, and the `performers → artists|participants`
 * rebuild — each of those PATCHes silently left the blob stale.
 *
 * Every test below shares the same invariant:
 *   PATCH(currentBlob, partial, entities).nextBlob
 *     ===
 *   projectEventToBlob(merged_final_state, entities)
 *
 * i.e. the adapter's `nextBlob` must match the projection applied to
 * the merged post-patch event state.
 */

import { describe, expect, test } from "bun:test";

import { buildSearchBlobUpdate } from "./search-blob-adapter";
import {
  projectEventToBlob,
  type ProjectEventEntity,
  type ProjectEventInput,
} from "../shared/search-blob/project";

/** Build a well-formed starting blob the way publish would. */
function baselineBlob(
  overrides: Partial<ProjectEventInput> = {},
  entities: readonly ProjectEventEntity[] = [],
): ReturnType<typeof projectEventToBlob> {
  const base: ProjectEventInput = {
    title: "Base Title",
    description: "Base description.",
    description_paragraphs: ["Old paragraph"],
    venue_name: "Paradiso",
    venue_city: "Amsterdam",
    event_type: "live",
    performers: ["Alice"],
    tags: ["jazz"],
    lineup_text: "Alice only",
    ticketing_url: "https://tickets.example/old",
    pricing: { currency: "EUR", amount: 10 },
    embed_urls: [],
    event_datetime: "2026-05-01T19:00:00+02:00",
    event_datetimes: ["2026-05-01T19:00:00+02:00"],
    event_datetime_ranges: [
      { start: "2026-05-01T19:00:00+02:00", stop: "2026-05-01T23:00:00+02:00" },
    ],
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
  };
  return projectEventToBlob({ ...base, ...overrides }, entities);
}

describe("buildSearchBlobUpdate — byte-equivalence with projection", () => {
  test("PATCH lineup_text rebuilds lineup_text and full_text (WP-01 regression)", () => {
    const current = baselineBlob();
    const partial = { lineup_text: "Alice + Bob (added)" };
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial,
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.hasPatches).toBe(true);
    expect(plan.nextBlob.lineup_text).toBe("Alice + Bob (added)");

    // Byte-equal to the publish path's projection for the merged state.
    const projected = projectEventToBlob(
      {
        title: "Base Title",
        description: "Base description.",
        description_paragraphs: ["Old paragraph"],
        venue_name: "Paradiso",
        venue_city: "Amsterdam",
        event_type: "live",
        performers: ["Alice"],
        tags: ["jazz"],
        lineup_text: "Alice + Bob (added)", // patched
        ticketing_url: "https://tickets.example/old",
        pricing: { currency: "EUR", amount: 10 },
        embed_urls: [],
        event_datetime: "2026-05-01T19:00:00+02:00",
        event_datetimes: ["2026-05-01T19:00:00+02:00"],
        event_datetime_ranges: [
          {
            start: "2026-05-01T19:00:00+02:00",
            stop: "2026-05-01T23:00:00+02:00",
          },
        ],
        is_cancelled: false,
        is_sold_out: false,
        is_postponed: false,
      },
      [],
    );
    expect(plan.nextBlob).toEqual(projected);
    // full_text picks up the new lineup text.
    expect(plan.nextBlob.full_text).toContain("Alice + Bob (added)");
  });

  test("PATCH description_paragraphs rebuilds array + full_text (WP-01 regression)", () => {
    const current = baselineBlob();
    const partial = { description_paragraphs: ["New first", "New second"] };
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial,
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.nextBlob.description_paragraphs).toEqual([
      "New first",
      "New second",
    ]);
    // Byte-equal to projection of merged state.
    const projected = baselineBlob({
      description_paragraphs: ["New first", "New second"],
    });
    expect(plan.nextBlob).toEqual(projected);
    expect(plan.nextBlob.full_text).toContain("New first");
    expect(plan.nextBlob.full_text).not.toContain("Old paragraph");
  });

  test("PATCH performers rebuilds artists + participants arrays (WP-01 regression)", () => {
    const current = baselineBlob({ performers: ["Alice"] });
    const partial = { performers: ["Alice", "Bob"] };
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial,
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.nextBlob.artists).toEqual(["Alice", "Bob"]);
    expect(plan.nextBlob.participants).toEqual(["Alice", "Bob"]);
    // Byte-equal to projection.
    const projected = baselineBlob({ performers: ["Alice", "Bob"] });
    expect(plan.nextBlob).toEqual(projected);
    // full_text now mentions Bob.
    expect(plan.nextBlob.full_text).toContain("Bob");
  });

  test("PATCH tags is byte-equivalent to projection", () => {
    const current = baselineBlob({ tags: ["jazz"] });
    const partial = { tags: ["electronic", "late-night"] };
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial,
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.nextBlob.tags).toEqual(["electronic", "late-night"]);
    const projected = baselineBlob({ tags: ["electronic", "late-night"] });
    expect(plan.nextBlob).toEqual(projected);
  });

  test("PATCH status flags is byte-equivalent to projection", () => {
    const current = baselineBlob();
    const partial = {
      is_cancelled: true,
      is_sold_out: true,
      is_postponed: false,
    };
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial,
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.nextBlob.is_cancelled).toBe(true);
    expect(plan.nextBlob.is_sold_out).toBe(true);
    const projected = baselineBlob({
      is_cancelled: true,
      is_sold_out: true,
      is_postponed: false,
    });
    expect(plan.nextBlob).toEqual(projected);
  });

  test("PATCH with entities present keeps them in artists + participants", () => {
    const current = baselineBlob({ performers: ["Alice"] }, [
      { name: "Host X", entity_type: "host" },
    ]);
    // Patch only the title — entities must survive in the rebuilt arrays.
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial: { title: "Renamed" },
      currentPerformers: ["Alice"],
      entities: [{ name: "Host X", entity_type: "host" }],
      startIndex: 1,
    });
    expect(plan.nextBlob.artists).toEqual(["Alice", "Host X"]);
    expect(plan.nextBlob.participants).toEqual(["Alice", "Host X"]);
    expect(plan.nextBlob.title).toBe("Renamed");
  });

  test("PATCH that performers-overwrites while entities unchanged rebuilds both arrays (cross-tx scenario)", () => {
    const current = baselineBlob({ performers: ["Alice"] }, [
      { name: "Host X", entity_type: "host" },
    ]);
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial: { performers: ["Alice", "Bob"] },
      currentPerformers: ["Alice"],
      entities: [{ name: "Host X", entity_type: "host" }],
      startIndex: 1,
    });
    expect(plan.nextBlob.artists).toEqual(["Alice", "Bob", "Host X"]);
    expect(plan.nextBlob.participants).toEqual(["Alice", "Bob", "Host X"]);
  });

  test("SQL plan emits one jsonb_set per changed key + full_text", () => {
    const current = baselineBlob();
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial: { title: "New", lineup_text: "X" },
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    // 2 changed keys + 1 full_text → 3 `jsonb_set(` calls nested.
    expect(plan.sqlFragment).toMatch(/jsonb_set/);
    const opens = plan.sqlFragment.match(/jsonb_set\(/g) ?? [];
    expect(opens.length).toBe(3);
    // Each jsonb_set contributes 2 params (path, value).
    expect(plan.params.length).toBe(6);
  });

  test("PATCH with no projected-key changes returns hasPatches=false", () => {
    const current = baselineBlob();
    const plan = buildSearchBlobUpdate({
      currentBlob: current,
      partial: {}, // nothing to patch
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    expect(plan.hasPatches).toBe(false);
    expect(plan.sqlFragment).toBe("");
  });
});

describe("buildSearchBlobUpdate — jsonb footgun compliance", () => {
  test("values are bound as text + cast to jsonb (never $N::jsonb on a JS string)", () => {
    const plan = buildSearchBlobUpdate({
      currentBlob: baselineBlob(),
      partial: { title: "New" },
      currentPerformers: ["Alice"],
      entities: [],
      startIndex: 1,
    });
    // The shape `($N::text)::jsonb` is the cast that survives the
    // postgres.js auto-encode footgun. See services/publish/search-blob.ts.
    expect(plan.sqlFragment).toMatch(/\(\$\d+::text\)::jsonb/);
    expect(plan.sqlFragment).not.toMatch(/\$\d+::jsonb(?!\))/);
  });
});
