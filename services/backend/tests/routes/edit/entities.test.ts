/**
 * Entity CRUD tests. We exercise the SQL strings directly to assert
 * the `ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type)` clause
 * is preserved verbatim and that the patchable column filter matches
 * the Python contract.
 */

import { describe, expect, test } from "bun:test";

import {
  deleteEntitiesByIds,
  ENTITY_PATCHABLE_COLS,
  fetchEntitiesOrdered,
  upsertEntity,
} from "../../../src/db/queries/edit";
import {
  entityKey,
  hasDuplicateNaturalKeys,
  hasEmptyIdentity,
  parseEntityId,
} from "../../../src/routes/edit/entities";

function makeRecordingSql(): {
  sql: Parameters<typeof upsertEntity>[0];
  last: { text?: string; params?: readonly unknown[] };
} {
  const last: { text?: string; params?: readonly unknown[] } = {};
  const unsafe = (text: string, params: readonly unknown[]) => {
    last.text = text;
    last.params = params;
    return Promise.resolve([{ entity_id: 42 }]);
  };
  const sql = { unsafe } as unknown as Parameters<typeof upsertEntity>[0];
  return { sql, last };
}

describe("upsertEntity()", () => {
  test("SQL contains the exact ON CONFLICT clause from Python", async () => {
    const { sql, last } = makeRecordingSql();
    const id = await upsertEntity(sql, {
      posterId: "p1",
      name: "  Alice  ",
      entity_type: "artist",
      description: null,
      event_role: null,
      linksJson: "[]",
      sortOrder: 0,
    });
    expect(id).toBe(42);
    expect(last.text).toContain(
      "ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type)",
    );
    expect(last.text).toContain("SET description = EXCLUDED.description");
    expect(last.text).toContain("event_role = EXCLUDED.event_role");
    expect(last.text).toContain("links = EXCLUDED.links");
    expect(last.text).toContain("updated_at = now()");
  });

  test("params pass through unchanged (free-form entity_type)", async () => {
    const { sql, last } = makeRecordingSql();
    await upsertEntity(sql, {
      posterId: "p1",
      name: "Charlie",
      entity_type: "Some Weird Free-Form Type",
      description: "desc",
      event_role: "host",
      linksJson: JSON.stringify([{ type: "ig", url: "https://ig/" }]),
      sortOrder: 3,
    });
    expect(last.params).toEqual([
      "p1",
      "Charlie",
      "Some Weird Free-Form Type",
      "desc",
      "host",
      JSON.stringify([{ type: "ig", url: "https://ig/" }]),
      3,
    ]);
  });

  // Regression for PR #126 Codex P1: the bulk-replace path must reorder
  // existing rows, which requires `sort_order` to be updated on conflict.
  // POST (create/upsert-touch) must NOT update it, or re-POSTing an
  // entity would silently bump it to the end of the list.
  test("default (POST path) does NOT overwrite sort_order on conflict", async () => {
    const { sql, last } = makeRecordingSql();
    await upsertEntity(sql, {
      posterId: "p1",
      name: "Alice",
      entity_type: "artist",
      description: null,
      event_role: null,
      linksJson: "[]",
      sortOrder: 0,
    });
    expect(last.text).not.toContain("sort_order = EXCLUDED.sort_order");
  });

  test("updateSortOrder: true (bulk-replace path) overwrites sort_order on conflict", async () => {
    const { sql, last } = makeRecordingSql();
    await upsertEntity(sql, {
      posterId: "p1",
      name: "Alice",
      entity_type: "artist",
      description: null,
      event_role: null,
      linksJson: "[]",
      sortOrder: 0,
      updateSortOrder: true,
    });
    expect(last.text).toContain("sort_order = EXCLUDED.sort_order");
    // Still sits inside the same DO UPDATE clause alongside the other
    // columns — sanity check we didn't double-write the statement.
    expect(last.text).toContain("SET");
    expect(last.text).toContain("description = EXCLUDED.description");
    expect(last.text).toContain("updated_at = now()");
  });

  // Regression for PR #126 Bugbot P1: bulk-replace must also overwrite
  // `name` so display-casing drift ("iguana death cult" → "Iguana Death
  // Cult") actually lands on disk. Default path (POST) must not, so a
  // careless re-add can't rewrite a hand-curated name.
  test("default (POST path) does NOT overwrite name on conflict", async () => {
    const { sql, last } = makeRecordingSql();
    await upsertEntity(sql, {
      posterId: "p1",
      name: "Alice",
      entity_type: "artist",
      description: null,
      event_role: null,
      linksJson: "[]",
      sortOrder: 0,
    });
    expect(last.text).not.toContain("name = EXCLUDED.name");
  });

  test("updateName: true (bulk-replace path) overwrites name on conflict", async () => {
    const { sql, last } = makeRecordingSql();
    await upsertEntity(sql, {
      posterId: "p1",
      name: "Alice",
      entity_type: "artist",
      description: null,
      event_role: null,
      linksJson: "[]",
      sortOrder: 0,
      updateName: true,
    });
    expect(last.text).toContain("name = EXCLUDED.name");
  });
});

describe("ENTITY_PATCHABLE_COLS", () => {
  test("matches the Python allowlist exactly", () => {
    const actual = [...ENTITY_PATCHABLE_COLS] as string[];
    actual.sort();
    expect(actual).toEqual(
      ["description", "entity_type", "event_role", "links", "name"],
    );
  });
});

// ---------------------------------------------------------------------------
// Bulk replace (`PUT /api/events/{posterId}/entities`) — unit layer.
// Route-level integration runs end-to-end against the live API.
// ---------------------------------------------------------------------------

describe("entityKey()", () => {
  test("collides on name whitespace and casing (matches DB unique constraint)", () => {
    expect(entityKey("Iguana Death Cult", "performer")).toBe(
      entityKey("  iguana death cult  ", "performer"),
    );
  });

  test("separates different entity_types for the same name", () => {
    expect(entityKey("Paradiso", "venue")).not.toBe(
      entityKey("Paradiso", "organiser"),
    );
  });
});

describe("fetchEntitiesOrdered()", () => {
  test("coerces entity_id string payloads to numbers", async () => {
    const sql = {
      async unsafe() {
        return [
          { entity_id: "1", name: "A", entity_type: "performer" },
          { entity_id: 2, name: "B", entity_type: "venue" },
        ];
      },
    } as unknown as Parameters<typeof fetchEntitiesOrdered>[0];
    const rows = await fetchEntitiesOrdered(sql, "poster-1");
    expect(rows).toEqual([
      { entity_id: 1, name: "A", entity_type: "performer" },
      { entity_id: 2, name: "B", entity_type: "venue" },
    ]);
  });
});

describe("deleteEntitiesByIds()", () => {
  test("no-ops when the id list is empty (no SQL roundtrip)", async () => {
    let calls = 0;
    const sql = {
      async unsafe() {
        calls++;
        return [];
      },
    } as unknown as Parameters<typeof deleteEntitiesByIds>[0];
    await deleteEntitiesByIds(sql, [], "poster-1");
    expect(calls).toBe(0);
  });

  test("binds poster_id and the id array to the DELETE statement", async () => {
    let captured: { text?: string; params?: readonly unknown[] } = {};
    const sql = {
      async unsafe(text: string, params: readonly unknown[]) {
        captured = { text, params };
        return [];
      },
    } as unknown as Parameters<typeof deleteEntitiesByIds>[0];
    await deleteEntitiesByIds(sql, [1, 2, 3], "poster-1");
    expect(captured.text).toContain("DELETE FROM entities");
    expect(captured.text).toContain("entity_id = ANY($2::int[])");
    expect(captured.params).toEqual(["poster-1", [1, 2, 3]]);
  });
});

// Regression for PR #126 Codex P2: `EntityDraftSchema.name.min(1)` runs
// before the post-parse normalizer's `.trim()`, so `"   "` slips past
// validation and collapses to `""`. The route must re-check the
// post-normalize identity before persisting.
// Regression for PR #126 Bugbot + Codex P2: duplicate natural keys in
// a bulk-replace payload silently collapse via `ON CONFLICT`, so the
// response's `count` overstates the persisted row count. We fail closed
// at the boundary instead — duplicates are almost always a caller-side
// payload-construction bug.
describe("hasDuplicateNaturalKeys()", () => {
  test("detects case/whitespace-insensitive duplicates", () => {
    expect(
      hasDuplicateNaturalKeys([
        { name: "Alice", entity_type: "performer" },
        { name: "  ALICE  ", entity_type: "performer" },
      ]),
    ).toBe(true);
  });

  test("treats different entity_types as non-duplicate", () => {
    expect(
      hasDuplicateNaturalKeys([
        { name: "Paradiso", entity_type: "venue" },
        { name: "Paradiso", entity_type: "organiser" },
      ]),
    ).toBe(false);
  });

  test("accepts empty and singleton lists", () => {
    expect(hasDuplicateNaturalKeys([])).toBe(false);
    expect(
      hasDuplicateNaturalKeys([{ name: "Alice", entity_type: "performer" }]),
    ).toBe(false);
  });
});

describe("hasEmptyIdentity()", () => {
  test("flags names that collapse to empty after trim", () => {
    expect(hasEmptyIdentity({ name: "", entity_type: "performer" })).toBe(true);
  });

  test("flags entity_types that collapse to empty after trim", () => {
    expect(hasEmptyIdentity({ name: "Alice", entity_type: "" })).toBe(true);
  });

  test("accepts normalized non-empty identities", () => {
    expect(
      hasEmptyIdentity({ name: "Alice", entity_type: "performer" }),
    ).toBe(false);
  });
});

// Regression: `Number.parseInt("123abc")` returns 123, which silently
// routed mutations to the wrong entity. The parser now rejects any
// token that is not a pure positive-integer string.
describe("parseEntityId()", () => {
  test("accepts positive integer strings", () => {
    expect(parseEntityId("1")).toBe(1);
    expect(parseEntityId("42")).toBe(42);
  });

  test("rejects numeric-prefix strings (parseInt truncation footgun)", () => {
    expect(parseEntityId("123abc")).toBeNull();
    expect(parseEntityId("1e3")).toBeNull();
    expect(parseEntityId("0x10")).toBeNull();
  });

  test("rejects non-positive, negative, and malformed values", () => {
    expect(parseEntityId("0")).toBeNull();
    expect(parseEntityId("-5")).toBeNull();
    expect(parseEntityId("")).toBeNull();
    expect(parseEntityId("abc")).toBeNull();
    expect(parseEntityId("3.14")).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// WP-01 regression: entity CRUD must rebuild `artists` + `participants`
// from `performers ∪ entityNames` on every mutation. We exercise the
// pure helper the route calls (`rebuildEntitySearchFields`) with the
// three lifecycle stages (create / update / delete) and assert the
// result is byte-equivalent to what `projectEventToBlob` would produce
// for the same final state.
// ---------------------------------------------------------------------------

import { rebuildEntitySearchFields } from "../../../src/services/shared/search-blob/pure";
import { projectEventToBlob } from "../../../src/services/shared/search-blob/project";

function seedBlob(performers: readonly string[], entities: readonly {
  name: string;
  entity_type: string;
}[]): ReturnType<typeof projectEventToBlob> {
  return projectEventToBlob(
    {
      title: "Gig",
      description: "Desc",
      venue_name: "Paradiso",
      venue_city: "Amsterdam",
      lineup_text: "lineup",
      tags: ["jazz"],
      performers: [...performers],
    },
    entities,
  );
}

describe("rebuildEntitySearchFields — WP-01 CRUD regression", () => {
  test("entity create appends name to artists + participants", () => {
    const performers = ["Alice"];
    const before = seedBlob(performers, []);
    const afterCreate = rebuildEntitySearchFields({
      blob: before,
      basePerformers: performers,
      entities: [{ name: "Bob", entity_type: "artist" }],
    });
    expect(afterCreate.artists).toEqual(["Alice", "Bob"]);
    expect(afterCreate.participants).toEqual(["Alice", "Bob"]);

    // Byte-equivalent to what `projectEventToBlob` would produce for
    // the same final event + entity state.
    const projected = seedBlob(performers, [
      { name: "Bob", entity_type: "artist" },
    ]);
    expect(afterCreate.artists).toEqual(projected.artists);
    expect(afterCreate.participants).toEqual(projected.participants);
    expect(afterCreate.full_text).toBe(projected.full_text);
  });

  test("entity update (rename) flows new name into artists + participants", () => {
    const performers = ["Alice"];
    const before = seedBlob(performers, [
      { name: "Old Name", entity_type: "host" },
    ]);
    const afterUpdate = rebuildEntitySearchFields({
      blob: before,
      basePerformers: performers,
      entities: [{ name: "New Name", entity_type: "host" }],
    });
    expect(afterUpdate.artists).toEqual(["Alice", "New Name"]);
    expect(afterUpdate.participants).toEqual(["Alice", "New Name"]);
    expect(afterUpdate.full_text).toContain("New Name");
    expect(afterUpdate.full_text).not.toContain("Old Name");
  });

  test("entity delete strips its name from artists + participants", () => {
    const performers = ["Alice"];
    const before = seedBlob(performers, [
      { name: "Bob", entity_type: "artist" },
      { name: "Host X", entity_type: "host" },
    ]);
    const afterDelete = rebuildEntitySearchFields({
      blob: before,
      basePerformers: performers,
      entities: [{ name: "Bob", entity_type: "artist" }], // Host X deleted
    });
    expect(afterDelete.artists).toEqual(["Alice", "Bob"]);
    expect(afterDelete.participants).toEqual(["Alice", "Bob"]);
    expect(afterDelete.full_text).not.toContain("Host X");

    const projected = seedBlob(performers, [
      { name: "Bob", entity_type: "artist" },
    ]);
    expect(afterDelete.artists).toEqual(projected.artists);
    expect(afterDelete.participants).toEqual(projected.participants);
  });
});
