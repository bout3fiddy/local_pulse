/**
 * Single source of truth for the **editable event field universe**.
 *
 * One entry per field drives:
 *   - `EventPatchSchema`                (derived via `buildPatchSchema`)
 *   - `SCHEMA_SECTIONS` / `EDITABLE_EVENT_FIELDS` (docs tables)
 *   - `AUDIT_REQUIRED_FIELDS`           (publish-audit gate)
 *   - Backend column partitioning       (scalar / array / jsonb / cast maps)
 *
 * Adding a new editable field is one entry in this file. Drift between
 * patch schema, docs, audit, and backend storage becomes impossible by
 * construction; the regression test in `field-registry.test.ts` locks it
 * in.
 *
 * Mirrors the established "one registry, many consumers" pattern from
 * `libs/api-contracts/src/embeds/registry.ts` and `src/mcp/registry.ts`.
 */
import { z } from "zod";

import { nullableOptional } from "../shared/nullable";
import type { AuditRequiredField } from "../docs/audit-required-fields";
import type { EditableField, SchemaSection } from "../docs/types";
import { EventDateRangeReadSchema } from "./detail";
import { EVENT_STATUS_FLAGS } from "./status-flags";

// ---------------------------------------------------------------------------
// Shared size limits — reused by the drafts schema so PATCH and draft caps
// never drift. Draft-only limits (counts, entity sub-limits) stay in
// `drafts/event-draft-data.ts`.
// ---------------------------------------------------------------------------

export const EVENT_FIELD_LIMITS = {
  MAX_TITLE_LENGTH: 200,
  MAX_VENUE_NAME_LENGTH: 200,
  MAX_VENUE_CITY_LENGTH: 100,
  MAX_DESCRIPTION_LENGTH: 1000,
  MAX_EVENT_TYPE_LENGTH: 64,
  MAX_LINEUP_TEXT_LENGTH: 2000,
  MAX_TICKETING_URL_LENGTH: 2000,
  MAX_PERFORMER_LENGTH: 200,
} as const;

// ---------------------------------------------------------------------------
// Entry shape
// ---------------------------------------------------------------------------

export type EventsTableCast = "::timestamptz" | "::timestamptz[]";

export type FieldStorage =
  | { readonly table: "events"; readonly kind: "scalar"; readonly cast?: EventsTableCast }
  | { readonly table: "events"; readonly kind: "array" }
  | { readonly table: "events"; readonly kind: "jsonb" }
  | { readonly table: "posters"; readonly kind: "direct"; readonly column: string }
  | { readonly table: "entities"; readonly kind: "separate-endpoint"; readonly endpoint: string };

/**
 * How `buildPatchSchema` wraps the inner schema into the PATCH wire type:
 *   - `nullableOptional` → absent / null / value (three-way intent)
 *   - `optionalBoolean`  → absent / value (no explicit-null; used for flags)
 *   - `not-patched`      → the field is documented here but not exposed via
 *     PATCH (e.g. `entities`, which routes to
 *     `PUT /api/events/{posterId}/entities`).
 */
export type PatchMode = "nullableOptional" | "optionalBoolean" | "not-patched";

export type EventFieldSurface = "patch" | "detail" | "draft" | "docs" | "cli-edit";

export interface EventFieldDisplay {
  readonly section: string;
  /** Line rendered under `SCHEMA_SECTIONS[...].fields`. */
  readonly schemaBlurb: string;
  /** Row rendered in `EDITABLE_EVENT_FIELDS`. */
  readonly editable: { readonly type: string; readonly constraint: string };
}

export interface EventFieldAudit {
  readonly required: boolean;
  /** Sibling fields in the same OR-group. */
  readonly oneOf?: readonly string[];
  /** Audit only runs when `is_music_event` is truthy (default). */
  readonly musicGated?: boolean;
}

export interface EventFieldEntry {
  readonly key: string;
  /** Inner Zod type — wrapped by `buildPatchSchema` per `patchMode`. */
  readonly schema: z.ZodTypeAny;
  readonly patchMode: PatchMode;
  readonly storage: FieldStorage;
  readonly display: EventFieldDisplay;
  readonly audit: EventFieldAudit;
  readonly surfaces: readonly EventFieldSurface[];
}

// ---------------------------------------------------------------------------
// Inner schemas — these are the Zod fragments wrapped into `EventPatchSchema`
// by `buildPatchSchema`. Preserves the pre-refactor PATCH wire behavior
// (e.g. `pricing` as free-form record, `embed_urls` as loose object array)
// to avoid breaking existing clients.
// ---------------------------------------------------------------------------

const { MAX_TITLE_LENGTH, MAX_DESCRIPTION_LENGTH, MAX_VENUE_NAME_LENGTH, MAX_VENUE_CITY_LENGTH } =
  EVENT_FIELD_LIMITS;
const { MAX_EVENT_TYPE_LENGTH, MAX_LINEUP_TEXT_LENGTH, MAX_TICKETING_URL_LENGTH, MAX_PERFORMER_LENGTH } =
  EVENT_FIELD_LIMITS;

const patchEmbedUrlSchema = z.object({
  url: z.string(),
  platform: z.string(),
  context: z.string().optional(),
});

// ---------------------------------------------------------------------------
// Registry
// ---------------------------------------------------------------------------

/**
 * Order matters: `SCHEMA_SECTIONS` and `EDITABLE_EVENT_FIELDS` render in
 * registry order (grouped by `display.section`). The schema-section order
 * is established by the first appearance of each section name below.
 */
export const EVENT_FIELD_REGISTRY: readonly EventFieldEntry[] = [
  // -- Core (required) ------------------------------------------------------
  {
    key: "title",
    schema: z.string().min(1).max(MAX_TITLE_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Core (required)",
      schemaBlurb: `title — event name (1-${MAX_TITLE_LENGTH} chars)`,
      editable: { type: "string", constraint: `1-${MAX_TITLE_LENGTH} chars` },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "venue_name",
    schema: z.string().min(1).max(MAX_VENUE_NAME_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Core (required)",
      schemaBlurb: `venue_name — venue name (1-${MAX_VENUE_NAME_LENGTH} chars)`,
      editable: { type: "string", constraint: `1-${MAX_VENUE_NAME_LENGTH} chars` },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "event_datetime_ranges",
    schema: z.array(EventDateRangeReadSchema),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "jsonb" },
    display: {
      section: "Core (required)",
      schemaBlurb:
        "event_datetime_ranges[] — at least one {start, stop?} with ISO 8601 datetimes",
      editable: {
        type: "object[]",
        constraint: "[{start, stop?}] with ISO 8601 datetimes (Europe/Amsterdam offset)",
      },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },

  // -- Discovery -----------------------------------------------------------
  {
    key: "venue_city",
    schema: z.string().max(MAX_VENUE_CITY_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "posters", kind: "direct", column: "venue_city" },
    display: {
      section: "Discovery",
      schemaBlurb: "venue_city — city where the venue is located",
      editable: { type: "string", constraint: `max ${MAX_VENUE_CITY_LENGTH} chars` },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "event_type",
    schema: z.string().max(MAX_EVENT_TYPE_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Discovery",
      schemaBlurb: "event_type — concert, club night, festival, exhibition, market, etc.",
      editable: { type: "string", constraint: `max ${MAX_EVENT_TYPE_LENGTH} chars` },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "tags",
    schema: z.array(z.string()),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "array" },
    display: {
      section: "Discovery",
      schemaBlurb: "tags[] — free-text tags for discoverability (e.g., techno, jazz, food)",
      editable: { type: "string[]", constraint: "" },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },

  // -- Content -------------------------------------------------------------
  {
    key: "description",
    schema: z.string().max(MAX_DESCRIPTION_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Content",
      schemaBlurb: `description — short event summary (max ${MAX_DESCRIPTION_LENGTH} chars)`,
      editable: { type: "string", constraint: `max ${MAX_DESCRIPTION_LENGTH} chars` },
    },
    audit: { required: true, oneOf: ["description", "description_paragraphs"] },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "description_paragraphs",
    schema: z.array(z.string()),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "array" },
    display: {
      section: "Content",
      schemaBlurb: "description_paragraphs[] — detailed body text (up to 10 paragraphs)",
      editable: { type: "string[]", constraint: "up to 10 paragraphs" },
    },
    audit: { required: true, oneOf: ["description", "description_paragraphs"] },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "performers",
    // Element max matches draft cap (200 chars per performer) — adding a
    // per-element max here closes the gap that let the backend write
    // performers the PATCH schema couldn't validate.
    schema: z.array(z.string().max(MAX_PERFORMER_LENGTH)),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "array" },
    display: {
      section: "Content",
      schemaBlurb: "performers[] — artist/performer names",
      editable: { type: "string[]", constraint: `max ${MAX_PERFORMER_LENGTH} chars each` },
    },
    audit: { required: true, oneOf: ["performers", "entities"], musicGated: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "lineup_text",
    schema: z.string().max(MAX_LINEUP_TEXT_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Content",
      schemaBlurb: "lineup_text — formatted lineup text",
      editable: { type: "string", constraint: `max ${MAX_LINEUP_TEXT_LENGTH} chars` },
    },
    audit: { required: false },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },

  // -- Pricing & tickets ---------------------------------------------------
  {
    key: "pricing",
    // PATCH accepts a free-form record; the draft path narrows to
    // `DraftPricingSchema` ({free, amount, currency}). The docs line
    // reflects the canonical draft shape.
    schema: z.record(z.string(), z.unknown()),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "jsonb" },
    display: {
      section: "Pricing & tickets",
      schemaBlurb: "pricing — {free: boolean, amount?: number, currency?: string}",
      editable: { type: "object", constraint: "{free, amount?, currency?}" },
    },
    audit: { required: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },
  {
    key: "ticketing_url",
    schema: z.string().max(MAX_TICKETING_URL_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "posters", kind: "direct", column: "ticketing_url" },
    display: {
      section: "Pricing & tickets",
      schemaBlurb: "ticketing_url — direct link to buy tickets",
      editable: { type: "string", constraint: `max ${MAX_TICKETING_URL_LENGTH} chars` },
    },
    audit: { required: false },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },

  // -- Entities ------------------------------------------------------------
  //
  // Entities are bulk-managed via `PUT /api/events/{posterId}/entities` —
  // they are NOT in `EventPatchSchema`. The registry records them purely
  // so the docs table advertises the endpoint routing.
  {
    key: "entities",
    schema: z.array(z.unknown()),
    patchMode: "not-patched",
    storage: {
      table: "entities",
      kind: "separate-endpoint",
      endpoint: "PUT /api/events/{posterId}/entities",
    },
    display: {
      section: "Entities",
      schemaBlurb:
        "entities[] — structured artist/person data with name, entity_type, description, event_role, links[] ({type, url})",
      editable: {
        type: "object[]",
        constraint:
          "CLI-settable on drafts (via PATCH /api/drafts/{id}) and on published events (via PUT /api/events/{id}/entities — atomic bulk replace). Per-entity POST/PATCH/DELETE remain available for granular edits.",
      },
    },
    audit: { required: true, oneOf: ["performers", "entities"], musicGated: true },
    surfaces: ["draft", "detail", "docs"],
  },

  // -- Embeds --------------------------------------------------------------
  {
    key: "embed_urls",
    schema: z.array(patchEmbedUrlSchema),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "jsonb" },
    display: {
      section: "Embeds & status",
      schemaBlurb:
        'embed_urls[] — up to 3 embeds with {url, platform} where platform is "spotify", "soundcloud", or "youtube"',
      editable: { type: "object[]", constraint: "[{url, platform, context?}]" },
    },
    audit: { required: false, musicGated: true },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  },

  // -- Status flags (Embeds & status) --------------------------------------
  //
  // Kept as three separate entries so `partitionByStorage` lists them as
  // scalar columns directly. Display metadata (labels, variants, render
  // priority) lives in `EVENT_STATUS_FLAGS` in `./status-flags.ts`.
  ...EVENT_STATUS_FLAGS.map<EventFieldEntry>((flag) => ({
    key: flag.key,
    schema: z.boolean(),
    patchMode: "optionalBoolean",
    storage: { table: "events", kind: "scalar" },
    display: {
      section: "Embeds & status",
      schemaBlurb: `${flag.key} — boolean status flag (${flag.label.toLowerCase()})`,
      editable: { type: "boolean", constraint: "" },
    },
    audit: { required: false },
    surfaces: ["patch", "draft", "detail", "docs", "cli-edit"],
  })),

  // -- Event datetime scalars (derived from ranges by the backend) --------
  //
  // `event_datetime` / `event_datetimes` are accepted on the wire and fold
  // into the scalars via `derivePatchDatetimes` inside the backend route.
  // They are in PATCH today (`EventPatchSchema`) for backwards compatibility
  // but are not in the docs table (callers should send
  // `event_datetime_ranges` exclusively; see `How To Test` step 1 in WP).
  // Registering them as `patchMode: "nullableOptional"` keeps the wire
  // contract unchanged.
  {
    key: "event_datetime",
    schema: z.string(),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar", cast: "::timestamptz" },
    display: {
      section: "Core (required)",
      schemaBlurb: "",
      editable: { type: "", constraint: "" },
    },
    audit: { required: false },
    surfaces: ["patch"],
  },
  {
    key: "event_datetimes",
    schema: z.array(z.string()),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar", cast: "::timestamptz[]" },
    display: {
      section: "Core (required)",
      schemaBlurb: "",
      editable: { type: "", constraint: "" },
    },
    audit: { required: false },
    surfaces: ["patch"],
  },
];

// ---------------------------------------------------------------------------
// Derivation helpers
// ---------------------------------------------------------------------------

/**
 * Wrap an inner schema per the registry's `patchMode`.
 *   - `nullableOptional`   → `nullableOptional(inner)` (three-way intent)
 *   - `optionalBoolean`    → `inner.optional()`        (absent or value)
 */
function wrapPatchField(mode: PatchMode, inner: z.ZodTypeAny): z.ZodTypeAny {
  switch (mode) {
    case "nullableOptional":
      return nullableOptional(inner);
    case "optionalBoolean":
      return (inner as z.ZodBoolean).optional();
    case "not-patched":
      throw new Error(
        `[field-registry] wrapPatchField should not be called for 'not-patched' entries`,
      );
  }
}

/**
 * Derive `EventPatchSchema` from the registry. Skips `patchMode:
 * "not-patched"` entries. Returns a `.strict()` object so unknown fields
 * are rejected with a 400.
 */
export function buildPatchSchema(
  registry: readonly EventFieldEntry[],
): z.ZodObject<Record<string, z.ZodTypeAny>, "strict"> {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const entry of registry) {
    if (entry.patchMode === "not-patched") continue;
    if (!entry.surfaces.includes("patch")) continue;
    shape[entry.key] = wrapPatchField(entry.patchMode, entry.schema);
  }
  return z.object(shape).strict();
}

export interface BackendColumnPartition {
  readonly scalarCols: readonly string[];
  readonly arrayCols: readonly string[];
  readonly jsonbCols: readonly string[];
  readonly casts: Readonly<Record<string, EventsTableCast>>;
  readonly posterDirect: Readonly<Record<string, string>>;
}

/**
 * Partition registry fields into the shape the PATCH route needs to build
 * the dynamic `UPDATE events SET ... WHERE poster_id = $N` statement.
 *
 * Skips `entities` (separate endpoint) and `not-patched` entries. Only
 * considers entries the PATCH schema actually accepts (so adding a new
 * registry entry without `surfaces: ["patch"]` does not silently widen
 * the backend write set).
 */
export function partitionByStorage(
  registry: readonly EventFieldEntry[],
): BackendColumnPartition {
  const scalarCols: string[] = [];
  const arrayCols: string[] = [];
  const jsonbCols: string[] = [];
  const casts: Record<string, EventsTableCast> = {};
  const posterDirect: Record<string, string> = {};

  for (const entry of registry) {
    if (entry.patchMode === "not-patched") continue;
    if (!entry.surfaces.includes("patch")) continue;
    const storage = entry.storage;
    if (storage.table === "events") {
      if (storage.kind === "scalar") {
        scalarCols.push(entry.key);
        if (storage.cast) casts[entry.key] = storage.cast;
      } else if (storage.kind === "array") {
        arrayCols.push(entry.key);
      } else {
        jsonbCols.push(entry.key);
      }
    } else if (storage.table === "posters" && storage.kind === "direct") {
      posterDirect[entry.key] = storage.column;
    }
  }

  return { scalarCols, arrayCols, jsonbCols, casts, posterDirect };
}

/**
 * Render the grouped schema-docs table. Groups by `display.section`,
 * preserves registry order within each group, establishes the section
 * order by first appearance. Entries with empty `schemaBlurb` are
 * elided (used for patch-only synthetic fields like `event_datetime`).
 */
export function renderSchemaSections(
  registry: readonly EventFieldEntry[],
): SchemaSection[] {
  const sections: SchemaSection[] = [];
  const byName = new Map<string, SchemaSection>();
  for (const entry of registry) {
    if (!entry.surfaces.includes("docs")) continue;
    if (!entry.display.schemaBlurb) continue;
    let section = byName.get(entry.display.section);
    if (!section) {
      section = { name: entry.display.section, fields: [] };
      sections.push(section);
      byName.set(entry.display.section, section);
    }
    section.fields.push(entry.display.schemaBlurb);
  }
  return sections;
}

/**
 * Render the flat editable-fields table (one row per entry, in registry
 * order). Entries with empty `editable.type` are elided (synthetic
 * datetime scalars).
 */
export function renderEditableFields(
  registry: readonly EventFieldEntry[],
): EditableField[] {
  const rows: EditableField[] = [];
  for (const entry of registry) {
    if (!entry.surfaces.includes("docs")) continue;
    if (!entry.display.editable.type) continue;
    rows.push({
      field: entry.key,
      type: entry.display.editable.type,
      constraint: entry.display.editable.constraint,
    });
  }
  return rows;
}

/**
 * Derive `AUDIT_REQUIRED_FIELDS`. Section names use the audit-specific
 * section labels (mirrors prose in `AUDIT_CHECKS`) rather than the
 * docs-display sections — the mapping is intentional and matches the
 * pre-refactor hand-written list.
 */
const AUDIT_SECTION_MAP: Readonly<Record<string, string>> = {
  title: "Core fields",
  venue_name: "Core fields",
  event_datetime_ranges: "Core fields",
  venue_city: "Discovery",
  event_type: "Discovery",
  tags: "Discovery",
  description: "Content",
  description_paragraphs: "Content",
  pricing: "Pricing",
  performers: "Lineup",
  entities: "Lineup",
};

export function auditRequiredKeys(
  registry: readonly EventFieldEntry[],
): readonly AuditRequiredField[] {
  const out: AuditRequiredField[] = [];
  for (const entry of registry) {
    if (!entry.audit.required) continue;
    const section = AUDIT_SECTION_MAP[entry.key];
    if (!section) {
      throw new Error(
        `[field-registry] missing AUDIT_SECTION_MAP entry for required field '${entry.key}'`,
      );
    }
    const base: AuditRequiredField = entry.audit.oneOf
      ? { field: entry.key, section, one_of: entry.audit.oneOf }
      : { field: entry.key, section };
    out.push(base);
  }
  return out;
}

/**
 * Convenience getter — find an entry by key or throw. Used internally
 * by tests.
 */
export function getFieldEntry(key: string): EventFieldEntry {
  const entry = EVENT_FIELD_REGISTRY.find((e) => e.key === key);
  if (!entry) {
    throw new Error(`[field-registry] no entry for '${key}'`);
  }
  return entry;
}
