/**
 * Pure, I/O-free helpers for the poster `search_blob` JSONB column.
 *
 * These functions are shared across the edit PATCH path (WP-09) and the
 * publish path (WP-10). Every function in this file is deterministic —
 * no DB, no HTTP, no filesystem — which makes it cheaply unit-testable.
 *
 * Port surface (from `edit_routes.py` + `publish_service.py`):
 *   - `build(input)`             — fresh blob (used by publish)
 *   - `patch(current, deltas)`   — merge deltas into an existing blob
 *   - `buildPatches(deltas, mapping)` — derive the jsonb_set ops from a
 *                                       partial patch body
 *   - `applyPatches(blob, ops)`  — apply the ops to an in-memory blob
 *                                 (caller is responsible for persistence)
 *   - `rebuildFullText(blob)`    — regenerate the `full_text` scalar
 *   - `coerceEventDatetimes(row)` — convert ISO string datetimes to Date
 *                                   instances for asyncpg/postgres.js
 *   - `rebuildEntitySearchFields(entities, basePerformers)` — recompute the
 *                                   `artists` + `participants` + `full_text`
 *                                   scalars after entity CRUD
 *
 * GUARDRAILS (see AGENTS.md):
 *   - Entity vocabulary (`entity_type`, `event_role`) is strictly free-form.
 *     Never introduce allowlists or normalization here.
 *   - Do not hardcode business logic tied to a particular locale / language.
 */

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

/**
 * The wire shape of the `search_blob` JSONB column. We keep it as an open
 * record because enrichment/migration can add auxiliary keys over time and
 * callers should treat unknown keys as opaque pass-through.
 */
export type SearchBlob = Record<string, unknown>;

/**
 * Individual jsonb_set op. `key` is the top-level blob key being set.
 * `jsonValue` is the serialized JSON string (same shape as Python emits so
 * the caller can pipe it straight into `jsonb_set(..., $N, $M::jsonb)`).
 */
export interface SearchBlobPatchOp {
  readonly key: string;
  readonly jsonValue: string;
}

/**
 * Simple ISO date container. When an event has a list of datetimes, the
 * blob tracks the first as `event_datetime` and the full list as
 * `event_datetimes` (Python parity).
 */
export interface EventDatetimeFields {
  readonly event_datetime: Date | string | null | undefined;
  readonly event_datetimes: readonly (Date | string)[] | null | undefined;
}

/**
 * Minimal entity shape consumed by `rebuildEntitySearchFields`.
 * `event_role` and `links` are ignored by the search-blob fields but are
 * accepted for caller ergonomics.
 */
export interface EntityLike {
  readonly name: string;
  readonly entity_type: string;
}

// ---------------------------------------------------------------------------
// build() — fresh blob from a canonical event draft (publish path)
// ---------------------------------------------------------------------------

/**
 * Canonical input to `build` — matches the structured draft fields that
 * publish receives. Unknown/extra fields are ignored so callers can pass
 * `EventDraftData` directly.
 */
export interface BuildSearchBlobInput {
  readonly title: string;
  readonly description?: string | null;
  readonly description_paragraphs?: readonly string[] | null;
  readonly venue_name: string;
  readonly venue_city?: string | null;
  readonly venue_maps_url?: string | null;
  readonly event_type?: string | null;
  readonly performers?: readonly string[] | null;
  readonly tags?: readonly string[] | null;
  readonly lineup_text?: string | null;
  readonly ticketing_url?: string | null;
  readonly pricing?: Record<string, unknown> | null;
  readonly event_datetime?: Date | string | null;
  readonly event_datetimes?: readonly (Date | string)[] | null;
  readonly event_datetime_ranges?: readonly Record<string, unknown>[] | null;
  readonly embed_urls?: readonly Record<string, unknown>[] | null;
  readonly is_cancelled?: boolean | null;
  readonly is_sold_out?: boolean | null;
  readonly is_postponed?: boolean | null;
  readonly entities?: readonly EntityLike[] | null;
}

function coerceString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const s = value.trim();
  return s.length === 0 ? null : s;
}

function coerceStringList(
  values: readonly unknown[] | null | undefined,
): string[] {
  if (!values) return [];
  const out: string[] = [];
  for (const v of values) {
    if (typeof v !== "string") continue;
    const s = v.trim();
    if (s.length > 0) out.push(s);
  }
  return out;
}

function toIso(value: Date | string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) {
    return Number.isFinite(value.getTime()) ? value.toISOString() : null;
  }
  return coerceString(value);
}

function toIsoList(
  values: readonly (Date | string)[] | null | undefined,
): string[] {
  if (!values) return [];
  const out: string[] = [];
  for (const v of values) {
    const iso = toIso(v);
    if (iso) out.push(iso);
  }
  return out;
}

/**
 * Build a fresh `search_blob` from a canonical draft. Mirrors
 * `PublishService._build_search_blob` on the Python side.
 *
 * Resulting shape preserves the Python field layout: scalar text fields,
 * list-of-string fields (`description_paragraphs`, `artists`,
 * `participants`, `tags`), and structured pass-through fields (`pricing`,
 * `embed_urls`, `event_datetime_ranges`). Flags are emitted as booleans.
 */
export function build(input: BuildSearchBlobInput): SearchBlob {
  const performers = coerceStringList(input.performers);
  const entityNames: string[] = [];
  const seen = new Set<string>(performers);
  for (const e of input.entities ?? []) {
    if (typeof e?.name !== "string") continue;
    const trimmed = e.name.trim();
    if (!trimmed || seen.has(trimmed)) continue;
    seen.add(trimmed);
    entityNames.push(trimmed);
  }
  const artists = [...performers, ...entityNames];
  const participants = [...performers, ...entityNames];

  const eventDatetimes = toIsoList(input.event_datetimes);
  let eventDatetime = toIso(input.event_datetime);
  if (!eventDatetime && eventDatetimes.length > 0) {
    eventDatetime = eventDatetimes[0] ?? null;
  }

  const blob: SearchBlob = {
    title: input.title,
    description: coerceString(input.description ?? null),
    description_paragraphs: coerceStringList(input.description_paragraphs),
    venue_name: input.venue_name,
    venue_city: coerceString(input.venue_city ?? null),
    venue_maps_url: coerceString(input.venue_maps_url ?? null),
    event_type: coerceString(input.event_type ?? null),
    lineup_text: coerceString(input.lineup_text ?? null),
    ticketing_url: coerceString(input.ticketing_url ?? null),
    artists,
    participants,
    tags: coerceStringList(input.tags),
    pricing: input.pricing ?? null,
    embed_urls: (input.embed_urls ?? []) as SearchBlob["embed_urls"],
    event_datetime: eventDatetime,
    event_datetimes: eventDatetimes,
    event_datetime_ranges: (input.event_datetime_ranges ??
      []) as SearchBlob["event_datetime_ranges"],
    is_cancelled: Boolean(input.is_cancelled),
    is_sold_out: Boolean(input.is_sold_out),
    is_postponed: Boolean(input.is_postponed),
  };
  blob.full_text = rebuildFullText(blob);
  return blob;
}

// ---------------------------------------------------------------------------
// patch() + applyPatches() — in-memory blob update (edit path)
// ---------------------------------------------------------------------------

/**
 * Merge a partial patch body into an existing blob, recompute `full_text`,
 * and return the new blob. Pure: no DB access. The caller decides whether
 * to persist.
 *
 * Semantics mirror `edit_routes.py::_apply_search_blob_patches`:
 *   - The partial `deltas` is converted to `SearchBlobPatchOp[]` via
 *     `buildPatches` (deriving JSONB-compatible serialized values).
 *   - Each op's `jsonValue` is JSON-parsed back into the in-memory blob
 *     so callers observing the returned blob see native types.
 *   - `full_text` is rebuilt and set as the final op.
 */
export function patch(
  current: SearchBlob | null | undefined,
  deltas: Record<string, unknown>,
): SearchBlob {
  const ops = buildPatches(deltas, DEFAULT_BLOB_STR_MAPPING);
  return applyPatches(current ?? {}, ops);
}

/**
 * Apply a precomputed op list to an in-memory blob. Each op's `jsonValue`
 * is JSON-decoded; if decoding fails we fall back to storing the raw
 * string. Caller can add/remove ops between `buildPatches` and
 * `applyPatches` if the route needs a secondary rewrite.
 */
export function applyPatches(
  blob: SearchBlob,
  ops: readonly SearchBlobPatchOp[],
): SearchBlob {
  const next: SearchBlob = { ...blob };
  for (const op of ops) {
    try {
      next[op.key] = JSON.parse(op.jsonValue) as unknown;
    } catch {
      next[op.key] = op.jsonValue;
    }
  }
  next.full_text = rebuildFullText(next);
  return next;
}

/**
 * Default string→blob key mapping mirroring the edit-routes.py list:
 *     title, description, event_datetime, venue_name, ticketing_url,
 *     venue_city, event_type
 * Callers can pass a different mapping when they need to restrict the
 * set of blob keys the patch can reach.
 */
export const DEFAULT_BLOB_STR_MAPPING: Readonly<Record<string, string>> =
  Object.freeze({
    title: "title",
    description: "description",
    event_datetime: "event_datetime",
    venue_name: "venue_name",
    ticketing_url: "ticketing_url",
    venue_city: "venue_city",
    event_type: "event_type",
  });

/**
 * Derive the ordered `jsonb_set` op list from a partial patch body.
 * Mirrors `edit_routes.py::_build_search_blob_patches` including the exact
 * handling of `pricing`, `tags`, `event_datetime{,s}`, datetime ranges,
 * and boolean flags. Caller-specified string-key mapping is applied last
 * so scalar string fields (`title`, `description`, ...) are serialized as
 * JSON-encoded strings.
 */
export function buildPatches(
  partial: Record<string, unknown>,
  blobStrMapping: Readonly<Record<string, string>> = DEFAULT_BLOB_STR_MAPPING,
): SearchBlobPatchOp[] {
  const out: Map<string, string> = new Map();

  if (Object.prototype.hasOwnProperty.call(partial, "pricing")) {
    out.set("pricing", JSON.stringify(partial.pricing ?? null));
  }
  if (Object.prototype.hasOwnProperty.call(partial, "tags")) {
    out.set("tags", JSON.stringify(partial.tags ?? null));
  }
  if (Object.prototype.hasOwnProperty.call(partial, "event_datetime_ranges")) {
    const ranges = (partial.event_datetime_ranges ?? []) as unknown;
    out.set("event_datetime_ranges", JSON.stringify(ranges));
  }

  if (Object.prototype.hasOwnProperty.call(partial, "event_datetimes")) {
    const raw = (partial.event_datetimes ?? []) as readonly unknown[];
    const serialized: (string | null)[] = [];
    for (const v of raw) {
      if (v instanceof Date) serialized.push(v.toISOString());
      else if (v === null || v === undefined) serialized.push(null);
      else serialized.push(String(v));
    }
    const cleaned = serialized.filter((s): s is string => typeof s === "string");
    out.set("event_datetimes", JSON.stringify(cleaned));
    out.set("event_datetime", JSON.stringify(cleaned[0] ?? null));
  } else if (Object.prototype.hasOwnProperty.call(partial, "event_datetime")) {
    const raw = partial.event_datetime;
    let value: string | null;
    if (raw instanceof Date) value = raw.toISOString();
    else if (raw === null || raw === undefined) value = null;
    else value = String(raw);
    out.set("event_datetimes", JSON.stringify(value ? [value] : []));
    out.set("event_datetime", JSON.stringify(value));
  }

  for (const flag of ["is_cancelled", "is_sold_out", "is_postponed"] as const) {
    if (Object.prototype.hasOwnProperty.call(partial, flag)) {
      out.set(flag, partial[flag] ? "true" : "false");
    }
  }

  // Apply the string→blob-key mapping last (Python's `update` order).
  for (const [patchKey, blobKey] of Object.entries(blobStrMapping)) {
    if (Object.prototype.hasOwnProperty.call(partial, patchKey)) {
      out.set(blobKey, JSON.stringify(partial[patchKey] ?? null));
    }
  }

  return Array.from(out, ([key, jsonValue]) => ({ key, jsonValue }));
}

// ---------------------------------------------------------------------------
// rebuildFullText() — concatenation used by search_tsv (pure)
// ---------------------------------------------------------------------------

const FULL_TEXT_SCALAR_KEYS = [
  "title",
  "description",
  "lineup_text",
  "venue_name",
  "venue_city",
  "event_type",
  "ticketing_url",
] as const;

const FULL_TEXT_LIST_KEYS = [
  "description_paragraphs",
  "artists",
  "participants",
  "tags",
  "style_tags",
  "mood_tags",
] as const;

/**
 * Concatenate every searchable text field on the blob into a single string,
 * matching the output of Python's `_rebuild_full_text`. Order is scalar
 * fields first (in declared order), then list-of-string fields — the
 * Postgres GENERATED `search_tsv` column consumes this field.
 */
export function rebuildFullText(blob: SearchBlob): string {
  const parts: string[] = [];
  for (const key of FULL_TEXT_SCALAR_KEYS) {
    const val = blob[key];
    if (typeof val === "string") {
      const trimmed = val.trim();
      if (trimmed) parts.push(trimmed);
    }
  }
  for (const key of FULL_TEXT_LIST_KEYS) {
    const val = blob[key];
    if (!Array.isArray(val)) continue;
    for (const item of val) {
      if (typeof item !== "string") continue;
      const trimmed = item.trim();
      if (trimmed) parts.push(trimmed);
    }
  }
  return parts.join(" ");
}

// ---------------------------------------------------------------------------
// coerceEventDatetimes() — ISO string → Date objects for the driver
// ---------------------------------------------------------------------------

/**
 * In-place coercion of `event_datetime` + `event_datetimes` fields to
 * Date objects. Returns a plain object with the coerced values so callers
 * that prefer immutability can opt out of the mutation.
 *
 * Mirrors `_coerce_event_datetimes` — tolerates both Date-already and
 * string values, emits a parsed `Date` per entry.
 */
export function coerceEventDatetimes<T extends Record<string, unknown>>(
  row: T,
): T & EventDatetimeFields {
  const copy: T = { ...row };
  if ("event_datetime" in copy) {
    const raw = copy.event_datetime;
    if (typeof raw === "string" && raw.length > 0) {
      const d = new Date(raw);
      (copy as Record<string, unknown>).event_datetime = Number.isFinite(
        d.getTime(),
      )
        ? d
        : null;
    }
  }
  if ("event_datetimes" in copy) {
    const raw = copy.event_datetimes as readonly unknown[] | null | undefined;
    const coerced: (Date | null)[] = [];
    for (const v of raw ?? []) {
      if (v instanceof Date) coerced.push(v);
      else if (typeof v === "string" && v.length > 0) {
        const d = new Date(v);
        coerced.push(Number.isFinite(d.getTime()) ? d : null);
      } else coerced.push(null);
    }
    (copy as Record<string, unknown>).event_datetimes = coerced.filter(
      (x): x is Date => x instanceof Date,
    );
  }
  return copy as T & EventDatetimeFields;
}

// ---------------------------------------------------------------------------
// rebuildEntitySearchFields() — after entity CRUD (pure)
// ---------------------------------------------------------------------------

/**
 * Regenerate `artists` + `participants` + `full_text` on an in-memory blob
 * given the canonical performers list (from the events row) and the
 * entities table ordered by `sort_order`. Mirrors
 * `edit_routes.py::_rebuild_entity_search_fields` exactly; the Python
 * version mutates the blob dict and re-saves it — this helper returns
 * the new in-memory blob so the caller can persist however it wants.
 */
export function rebuildEntitySearchFields(args: {
  blob: SearchBlob;
  basePerformers: readonly string[];
  entities: readonly EntityLike[];
}): SearchBlob {
  const seen = new Set<string>();
  const artists: string[] = [];
  const participants: string[] = [];

  for (const name of args.basePerformers) {
    if (typeof name !== "string") continue;
    if (seen.has(name)) continue;
    seen.add(name);
    artists.push(name);
    participants.push(name);
  }

  for (const e of args.entities) {
    if (typeof e?.name !== "string") continue;
    const name = e.name;
    if (seen.has(name)) continue;
    seen.add(name);
    artists.push(name);
    participants.push(name);
  }

  const next: SearchBlob = { ...args.blob };
  next.artists = artists;
  next.participants = participants;
  next.full_text = rebuildFullText(next);
  return next;
}

// ---------------------------------------------------------------------------
// Convenience — parse + stringify helpers so callers don't re-implement them
// ---------------------------------------------------------------------------

/**
 * Safe JSON parse for `search_blob` values that may arrive as dicts or
 * as JSON strings (postgres.js + asyncpg differ). Returns `null` if the
 * value is not a JSON object.
 */
export function parseSearchBlob(
  value: unknown,
): SearchBlob | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "object" && !Array.isArray(value)) {
    return value as SearchBlob;
  }
  if (typeof value !== "string") return null;
  try {
    const parsed = JSON.parse(value) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed as SearchBlob;
    }
  } catch {
    return null;
  }
  return null;
}
