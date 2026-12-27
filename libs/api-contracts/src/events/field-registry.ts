/**
 * Single source of truth for the editable event field universe. One
 * entry per field drives `EventPatchSchema`, the docs tables, the audit
 * gate, and the backend column partitioning.
 *
 * Mirrors `src/embeds/registry.ts` and `src/mcp/registry.ts`.
 */
import { z } from "zod";

import { countryNameFromCode } from "../data/locale";
import { nullableOptional } from "../shared/nullable";
import { PricingSchema } from "../shared/pricing";
import type { AuditRequiredField } from "../docs/audit-required-fields";
import type { EditableField, SchemaSection } from "../docs/types";
import { EventDateRangeReadSchema } from "./detail";
import { EVENT_STATUS_FLAGS } from "./status-flags";

// ---------------------------------------------------------------------------
// Shared size limits — reused by the drafts schema so PATCH and draft caps
// never drift. Draft-only caps (counts, entity sub-limits) stay in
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
  MAX_PERFORMERS_COUNT: 50,
} as const;

/** ISO 3166-1 alpha-2 code, e.g. `NL`, `ES`, `GB`. */
export const CountryCodeSchema = z
  .string()
  .refine((code) => countryNameFromCode(code) !== null, {
    message: "Use a two-letter ISO country code in capitals, e.g. NL, ES or GB.",
  });

// ---------------------------------------------------------------------------
// Entry shape
// ---------------------------------------------------------------------------

export type EventsTableCast = "::timestamptz" | "::timestamptz[]";

export type FieldStorage =
  | { readonly table: "events"; readonly kind: "scalar"; readonly cast?: EventsTableCast }
  | { readonly table: "events"; readonly kind: "array" }
  | { readonly table: "events"; readonly kind: "jsonb" }
  | { readonly table: "posters"; readonly kind: "direct"; readonly column: string }
  // No direct column on `events` or `posters`: the field lives only in
  // `posters.search_blob` (jsonb_set by the edit route's search-blob
  // adapter; emitted into the blob at publish time). The PATCH layer
  // accepts the field but skips any column UPDATE — the schema has no
  // such column, so including one would raise `undefined_column`.
  | { readonly table: "posters"; readonly kind: "search-blob-only" }
  | { readonly table: "entities"; readonly kind: "separate-endpoint"; readonly endpoint: string };

/**
 * How `buildPatchSchema` wraps the inner schema:
 *   - `nullableOptional` → absent / null / value (three-way intent)
 *   - `optionalBoolean`  → absent / value (no explicit-null; used for flags)
 *   - `not-patched`      → documented in the registry but not exposed
 *     via PATCH (e.g. `entities`, which routes to
 *     `PUT /api/events/{posterId}/entities`).
 */
export type PatchMode = "nullableOptional" | "optionalBoolean" | "not-patched";

export interface EventFieldDisplay {
  readonly section: string;
  readonly schemaBlurb: string;
  readonly editable: { readonly type: string; readonly constraint: string };
}

export interface EventFieldAudit {
  readonly required: boolean;
  /** Section name used by `AUDIT_CHECKS` — required when `required: true`. */
  readonly auditSection?: string;
  readonly oneOf?: readonly string[];
  readonly musicGated?: boolean;
}

export interface EventFieldEntry {
  readonly key: string;
  readonly schema: z.ZodTypeAny;
  readonly patchMode: PatchMode;
  readonly storage: FieldStorage;
  /** Absent → field is not rendered in docs (e.g. synthetic PATCH scalars). */
  readonly display?: EventFieldDisplay;
  readonly audit: EventFieldAudit;
}

// ---------------------------------------------------------------------------
// Inner schemas — wrapped into `EventPatchSchema` by `buildPatchSchema`.
// Preserves pre-refactor wire behavior (e.g. `pricing` as free-form record).
// ---------------------------------------------------------------------------

const {
  MAX_TITLE_LENGTH,
  MAX_DESCRIPTION_LENGTH,
  MAX_VENUE_NAME_LENGTH,
  MAX_VENUE_CITY_LENGTH,
  MAX_EVENT_TYPE_LENGTH,
  MAX_LINEUP_TEXT_LENGTH,
  MAX_TICKETING_URL_LENGTH,
  MAX_PERFORMER_LENGTH,
  MAX_PERFORMERS_COUNT,
} = EVENT_FIELD_LIMITS;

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
 * registry order, grouped by `display.section` (first appearance wins).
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
    audit: { required: true, auditSection: "Core fields" },
  },
  {
    // Venue name has no direct column on `events` or `posters`. It is
    // projected into `posters.search_blob` by the publish/edit
    // pipelines; any attempt to emit `UPDATE events SET venue_name = ...`
    // would raise `undefined_column`.
    key: "venue_name",
    schema: z.string().min(1).max(MAX_VENUE_NAME_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "posters", kind: "search-blob-only" },
    display: {
      section: "Core (required)",
      schemaBlurb: `venue_name — venue name (1-${MAX_VENUE_NAME_LENGTH} chars)`,
      editable: { type: "string", constraint: `1-${MAX_VENUE_NAME_LENGTH} chars` },
    },
    audit: { required: true, auditSection: "Core fields" },
  },
  {
    key: "event_datetime_ranges",
    schema: z.array(EventDateRangeReadSchema),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "jsonb" },
    display: {
      section: "Core (required)",
      schemaBlurb:
        "event_datetime_ranges[] — at least one {start, stop?} with ISO 8601 datetimes; a long run is one range with weekdays[] (1 = Monday) and except[] (closed days)",
      editable: {
        type: "object[]",
        constraint: "[{start, stop?}] with ISO 8601 datetimes (Europe/Amsterdam offset)",
      },
    },
    audit: { required: true, auditSection: "Core fields" },
  },

  // -- Discovery -----------------------------------------------------------
  {
    // Venue city has no direct column on `posters`. It is projected
    // into `posters.search_blob` by the publish/edit pipelines; any
    // attempt to emit `UPDATE posters SET venue_city = ...` would raise
    // `undefined_column`.
    key: "venue_city",
    schema: z.string().max(MAX_VENUE_CITY_LENGTH),
    patchMode: "nullableOptional",
    storage: { table: "posters", kind: "search-blob-only" },
    display: {
      section: "Discovery",
      schemaBlurb: "venue_city — city where the venue is located",
      editable: { type: "string", constraint: `max ${MAX_VENUE_CITY_LENGTH} chars` },
    },
    audit: { required: true, auditSection: "Discovery" },
  },
  {
    key: "venue_country",
    schema: CountryCodeSchema,
    patchMode: "nullableOptional",
    storage: { table: "posters", kind: "search-blob-only" },
    display: {
      section: "Discovery",
      schemaBlurb:
        "venue_country — two-letter ISO country code of the venue, e.g. NL, ES, GB (looked up from the venue when left out)",
      editable: { type: "string", constraint: "ISO 3166-1 alpha-2, e.g. NL" },
    },
    audit: { required: false },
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
    audit: { required: true, auditSection: "Discovery" },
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
    audit: { required: true, auditSection: "Discovery" },
  },

  // -- Content -------------------------------------------------------------
  // `description` AND `description_paragraphs` are BOTH required for every
  // publishable event. The substantiveness contract — ≥60 chars / ≥10
  // words on `description`, ≥2 paragraphs of 4–5 sentences each — is
  // enforced by the audit functions, not the schema, so the loose Zod
  // shape stays unchanged.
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
    audit: {
      required: true,
      auditSection: "Content",
    },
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
    audit: {
      required: true,
      auditSection: "Content",
    },
  },
  {
    // Per-element max and array-length cap match the draft cap — closes
    // the gap that let the backend write performers the PATCH schema
    // couldn't validate.
    key: "performers",
    schema: z.array(z.string().max(MAX_PERFORMER_LENGTH)).max(MAX_PERFORMERS_COUNT),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "array" },
    display: {
      section: "Content",
      schemaBlurb: "performers[] — artist/performer names",
      editable: { type: "string[]", constraint: `max ${MAX_PERFORMER_LENGTH} chars each` },
    },
    audit: {
      required: true,
      auditSection: "Lineup",
      oneOf: ["performers", "entities"],
      musicGated: true,
    },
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
  },

  // -- Pricing & tickets ---------------------------------------------------
  {
    // Strict shape: unknown keys raise 400 instead of writing junk to
    // the jsonb column. Same `PricingSchema` the draft path uses.
    key: "pricing",
    schema: PricingSchema,
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "jsonb" },
    display: {
      section: "Pricing & tickets",
      schemaBlurb: "pricing — {free?: boolean, amount?: number, currency?: string}",
      editable: { type: "object", constraint: "{free?, amount?, currency?}" },
    },
    audit: { required: true, auditSection: "Pricing" },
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
  },

  // -- Entities (routed to PUT /api/events/{posterId}/entities) ------------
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
    audit: {
      required: true,
      auditSection: "Lineup",
      oneOf: ["performers", "entities"],
      musicGated: true,
    },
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
  },

  // -- Status flags — display metadata lives in EVENT_STATUS_FLAGS --------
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
  })),

  {
    key: "start_time_unknown",
    schema: z.boolean(),
    patchMode: "optionalBoolean",
    storage: { table: "posters", kind: "search-blob-only" },
    display: {
      section: "Embeds & status",
      schemaBlurb:
        "start_time_unknown — true when the source gives a date but no start time (put 12:00 in start; needs ticketing_url)",
      editable: { type: "boolean", constraint: "" },
    },
    audit: { required: false },
  },

  // -- Synthetic PATCH-only scalars (folded from event_datetime_ranges by
  // `derivePatchDatetimes` inside the backend route). Not in docs.
  {
    key: "event_datetime",
    schema: z.string(),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar", cast: "::timestamptz" },
    audit: { required: false },
  },
  {
    key: "event_datetimes",
    schema: z.array(z.string()),
    patchMode: "nullableOptional",
    storage: { table: "events", kind: "scalar", cast: "::timestamptz[]" },
    audit: { required: false },
  },
];

// ---------------------------------------------------------------------------
// Derivation helpers
// ---------------------------------------------------------------------------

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

/** Returns a `.strict()` object so unknown fields get rejected with a 400. */
export function buildPatchSchema(
  registry: readonly EventFieldEntry[],
): z.ZodObject<Record<string, z.ZodTypeAny>, "strict"> {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const entry of registry) {
    if (entry.patchMode === "not-patched") continue;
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
    const storage = entry.storage;
    if (storage.table === "events") {
      if (storage.kind === "scalar") {
        scalarCols.push(entry.key);
        if (storage.cast) casts[entry.key] = storage.cast;
      } else if (storage.kind === "array") {
        arrayCols.push(entry.key);
      } else if (storage.kind === "jsonb") {
        jsonbCols.push(entry.key);
      }
    } else if (storage.table === "posters" && storage.kind === "direct") {
      posterDirect[entry.key] = storage.column;
    }
    // `posters.search-blob-only` and `entities.separate-endpoint` are
    // intentionally skipped — they have no events/posters column to
    // write; persistence is handled elsewhere (search-blob adapter /
    // entities route).
  }

  return { scalarCols, arrayCols, jsonbCols, casts, posterDirect };
}

export function renderSchemaSections(
  registry: readonly EventFieldEntry[],
): SchemaSection[] {
  const sections: SchemaSection[] = [];
  const byName = new Map<string, SchemaSection>();
  for (const entry of registry) {
    if (!entry.display) continue;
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

export function renderEditableFields(
  registry: readonly EventFieldEntry[],
): EditableField[] {
  const rows: EditableField[] = [];
  for (const entry of registry) {
    if (!entry.display) continue;
    rows.push({
      field: entry.key,
      type: entry.display.editable.type,
      constraint: entry.display.editable.constraint,
    });
  }
  return rows;
}

export function auditRequiredKeys(
  registry: readonly EventFieldEntry[],
): readonly AuditRequiredField[] {
  const out: AuditRequiredField[] = [];
  for (const entry of registry) {
    if (!entry.audit.required) continue;
    const section = entry.audit.auditSection;
    if (!section) {
      throw new Error(
        `[field-registry] required field '${entry.key}' is missing \`audit.auditSection\``,
      );
    }
    out.push(
      entry.audit.oneOf
        ? { field: entry.key, section, one_of: entry.audit.oneOf }
        : { field: entry.key, section },
    );
  }
  return out;
}

export function getFieldEntry(key: string): EventFieldEntry {
  const entry = EVENT_FIELD_REGISTRY.find((e) => e.key === key);
  if (!entry) throw new Error(`[field-registry] no entry for '${key}'`);
  return entry;
}
