/**
 * Drift-regression guardrail for `EVENT_FIELD_REGISTRY`.
 *
 * WP-07: the event field universe has one source of truth. These tests
 * fail on `main` (pre-refactor) and pass on branch. They lock in:
 *   - patch schema shape matches registry (keys, order)
 *   - docs tables match registry (SCHEMA_SECTIONS, EDITABLE_EVENT_FIELDS)
 *   - audit required list matches registry
 *   - backend column partitioning matches registry
 *   - no ghost fields (`location` is gone)
 *   - no size drift (EVENT_FIELD_LIMITS matches Zod `max` introspection)
 */
import { describe, expect, test } from "bun:test";
import { z } from "zod";

import { AUDIT_REQUIRED_FIELDS } from "../docs/audit-required-fields";
import { EDITABLE_EVENT_FIELDS, SCHEMA_SECTIONS } from "../docs/schema";
import { EventPatchSchema } from "./patch";
import {
  EVENT_FIELD_LIMITS,
  EVENT_FIELD_REGISTRY,
  auditRequiredKeys,
  buildPatchSchema,
  partitionByStorage,
  renderEditableFields,
  renderSchemaSections,
} from "./field-registry";

describe("EVENT_FIELD_REGISTRY drift regression", () => {
  test("EventPatchSchema.shape keys match patch-surface registry entries, in order", () => {
    const patchKeys = EVENT_FIELD_REGISTRY.filter(
      (e) => e.patchMode !== "not-patched",
    ).map((e) => e.key);
    expect(Object.keys(EventPatchSchema.shape)).toEqual(patchKeys);
  });

  test("EventPatchSchema equals buildPatchSchema(REGISTRY) structurally", () => {
    const rebuilt = buildPatchSchema(EVENT_FIELD_REGISTRY);
    expect(Object.keys(rebuilt.shape)).toEqual(Object.keys(EventPatchSchema.shape));
  });

  test("SCHEMA_SECTIONS equals renderSchemaSections(REGISTRY)", () => {
    expect(SCHEMA_SECTIONS).toEqual(renderSchemaSections(EVENT_FIELD_REGISTRY));
  });

  test("EDITABLE_EVENT_FIELDS equals renderEditableFields(REGISTRY)", () => {
    expect(EDITABLE_EVENT_FIELDS).toEqual(renderEditableFields(EVENT_FIELD_REGISTRY));
  });

  test("AUDIT_REQUIRED_FIELDS equals auditRequiredKeys(REGISTRY)", () => {
    expect(AUDIT_REQUIRED_FIELDS).toEqual(auditRequiredKeys(EVENT_FIELD_REGISTRY));
  });

  test("ghost `location` field is not in the docs table", () => {
    expect(EDITABLE_EVENT_FIELDS.find((f) => f.field === "location")).toBeUndefined();
    expect(EVENT_FIELD_REGISTRY.find((e) => e.key === "location")).toBeUndefined();
  });

  test("`performers` is a PATCH surface (no dead backend column write)", () => {
    const performers = EVENT_FIELD_REGISTRY.find((e) => e.key === "performers");
    expect(performers).toBeDefined();
    expect(performers?.patchMode).not.toBe("not-patched");
    expect(EventPatchSchema.shape.performers).toBeDefined();
  });

  test("`entities` is documented but NOT on the PATCH surface", () => {
    const entities = EVENT_FIELD_REGISTRY.find((e) => e.key === "entities");
    expect(entities).toBeDefined();
    expect(entities?.patchMode).toBe("not-patched");
    expect(Object.keys(EventPatchSchema.shape)).not.toContain("entities");
  });

  test("partitionByStorage produces the expected backend column lists", () => {
    const parts = partitionByStorage(EVENT_FIELD_REGISTRY);
    // Scalar columns — events columns that actually exist in the
    // schema. `venue_name`, `venue_city`, and other search-blob-only
    // fields are intentionally absent; they persist via the edit
    // route's search-blob adapter, not a column UPDATE.
    expect(parts.scalarCols).toEqual([
      "title",
      "event_type",
      "description",
      "lineup_text",
      "is_cancelled",
      "is_sold_out",
      "is_postponed",
      "event_datetime",
      "event_datetimes",
    ]);
    expect(parts.arrayCols).toEqual(["tags", "description_paragraphs", "performers"]);
    expect(parts.jsonbCols).toEqual(["event_datetime_ranges", "pricing", "embed_urls"]);
    expect(parts.casts).toEqual({
      event_datetime: "::timestamptz",
      event_datetimes: "::timestamptz[]",
    });
    expect(parts.posterDirect).toEqual({
      ticketing_url: "ticketing_url",
    });
  });

  test("search-blob-only fields never leak into column maps (undefined_column regression)", () => {
    // Regression guard for PR #134 findings: earlier iterations mapped
    // `venue_name` to `events.scalar` and `venue_city` to
    // `posters.direct`, which made the PATCH runtime emit
    // `UPDATE events SET venue_name = …` / `UPDATE posters SET venue_city = …`
    // against a schema where neither column exists — the route failed
    // with `undefined_column` instead of updating the event.
    const parts = partitionByStorage(EVENT_FIELD_REGISTRY);
    for (const key of ["venue_name", "venue_city"] as const) {
      expect(parts.scalarCols).not.toContain(key);
      expect(parts.arrayCols).not.toContain(key);
      expect(parts.jsonbCols).not.toContain(key);
      expect(Object.prototype.hasOwnProperty.call(parts.posterDirect, key)).toBe(false);
    }
    // But they MUST still be on the PATCH surface so the edit route
    // accepts them and the search-blob adapter can persist them.
    expect(Object.keys(EventPatchSchema.shape)).toContain("venue_name");
    expect(Object.keys(EventPatchSchema.shape)).toContain("venue_city");
  });
});

describe("EVENT_FIELD_REGISTRY — Zod/docs constraint alignment", () => {
  type FieldLimitCheck = { key: string; limit: number; constraint: string };
  const stringLimitChecks: FieldLimitCheck[] = [
    { key: "title", limit: EVENT_FIELD_LIMITS.MAX_TITLE_LENGTH, constraint: "1-200 chars" },
    { key: "venue_name", limit: EVENT_FIELD_LIMITS.MAX_VENUE_NAME_LENGTH, constraint: "1-200 chars" },
    { key: "venue_city", limit: EVENT_FIELD_LIMITS.MAX_VENUE_CITY_LENGTH, constraint: "max 100 chars" },
    { key: "event_type", limit: EVENT_FIELD_LIMITS.MAX_EVENT_TYPE_LENGTH, constraint: "max 64 chars" },
    { key: "description", limit: EVENT_FIELD_LIMITS.MAX_DESCRIPTION_LENGTH, constraint: "max 1000 chars" },
    { key: "lineup_text", limit: EVENT_FIELD_LIMITS.MAX_LINEUP_TEXT_LENGTH, constraint: "max 2000 chars" },
    { key: "ticketing_url", limit: EVENT_FIELD_LIMITS.MAX_TICKETING_URL_LENGTH, constraint: "max 2000 chars" },
  ];

  test.each(stringLimitChecks)(
    "registry entry `$key` Zod max equals EVENT_FIELD_LIMITS ($limit) and renders docs constraint `$constraint`",
    ({ key, limit, constraint }) => {
      const entry = EVENT_FIELD_REGISTRY.find((e) => e.key === key);
      expect(entry).toBeDefined();
      const inner = entry!.schema;
      expect(inner).toBeInstanceOf(z.ZodString);
      expect((inner as z.ZodString).maxLength).toBe(limit);
      expect(entry!.display?.editable.constraint).toBe(constraint);
    },
  );

  test("PATCH `performers` caps array length at MAX_PERFORMERS_COUNT (parity with draft)", () => {
    // Regression guard: the draft schema caps `performers` at 50; the PATCH
    // schema must do the same so a client cannot slip an oversized array
    // past the PATCH gate into `events.performers`.
    const cap = EVENT_FIELD_LIMITS.MAX_PERFORMERS_COUNT;
    const within = Array.from({ length: cap }, (_, i) => `p${i}`);
    const over = Array.from({ length: cap + 1 }, (_, i) => `p${i}`);
    expect(EventPatchSchema.safeParse({ performers: within }).success).toBe(true);
    expect(EventPatchSchema.safeParse({ performers: over }).success).toBe(false);
  });

  test("no docs row declares a size larger than the registry's Zod cap", () => {
    // Guards against the pre-refactor drift where docs said "title max 500"
    // while Zod said 200. Any docs row with a numeric constraint must be
    // consistent with the registry entry's Zod schema.
    for (const entry of EVENT_FIELD_REGISTRY) {
      if (!(entry.schema instanceof z.ZodString)) continue;
      if (!entry.display) continue;
      const maxLen = entry.schema.maxLength;
      if (maxLen == null) continue;
      const constraint = entry.display.editable.constraint;
      const numericMatches = constraint.match(/\d+/g) ?? [];
      for (const num of numericMatches) {
        const docNumber = Number(num);
        if (docNumber > maxLen) {
          throw new Error(
            `[drift] docs row for '${entry.key}' mentions ${docNumber} but Zod cap is ${maxLen}`,
          );
        }
      }
    }
  });
});
