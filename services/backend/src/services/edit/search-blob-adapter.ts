/**
 * Route-local adapter wrapping the pure search-blob projection with DB
 * binding generation. The route handler passes the current blob, the
 * patch body, and the current entity-name list (fetched once per
 * PATCH); the adapter returns the `search_blob = jsonb_set(...)` SQL
 * fragment and the parameters to append.
 *
 * WP-01: the previous implementation ran a hand-rolled mapping
 * (`DEFAULT_BLOB_STR_MAPPING`) which silently omitted `lineup_text`,
 * `description_paragraphs`, and the `performers → artists|participants`
 * rebuild. Any PATCH to those fields left `search_blob` stale and
 * corrupted the generated `search_tsv`. The adapter now funnels through
 * `projectEventToBlob` so publish and edit both derive the blob via one
 * projection, then emits `jsonb_set` ops by diffing the resulting blob
 * against the current one — one op per changed key.
 *
 * The SQL surface per PATCH is unchanged: a single assignment of
 * `search_blob = jsonb_set(jsonb_set(..., k1, v1), k2, v2, ...)` with
 * each value bound as text and cast to jsonb to dodge the postgres.js
 * auto-encode footgun documented in `services/publish/search-blob.ts`.
 */

import {
  parseSearchBlob,
  type SearchBlob,
} from "../shared/search-blob/pure";
import {
  projectEventToBlob,
  type ProjectEventEntity,
  type ProjectEventInput,
} from "../shared/search-blob/project";

/** Blob keys that the edit PATCH is allowed to overwrite via `jsonb_set`. */
const PROJECTED_BLOB_KEYS = [
  "title",
  "description",
  "description_paragraphs",
  "venue_name",
  "venue_city",
  "venue_maps_url",
  "event_type",
  "lineup_text",
  "ticketing_url",
  "artists",
  "participants",
  "tags",
  "pricing",
  "embed_urls",
  "event_datetime",
  "event_datetimes",
  "event_datetime_ranges",
  "is_cancelled",
  "is_sold_out",
  "is_postponed",
] as const;

type ProjectedBlobKey = (typeof PROJECTED_BLOB_KEYS)[number];

export interface BuildSearchBlobUpdateArgs {
  /** Current blob as read from the DB (may be null for pristine rows). */
  readonly currentBlob: SearchBlob | null;
  /** Partial patch body — only fields present are applied. */
  readonly partial: Record<string, unknown>;
  /**
   * Canonical `events.performers` list. Pass the current DB value; the
   * adapter overrides with `partial.performers` only when the patch
   * explicitly includes it.
   */
  readonly currentPerformers: readonly string[];
  /**
   * Canonical entity-name list (ordered by `sort_order`). Required so
   * the projection can rebuild `artists`/`participants` from
   * `performers ∪ entityNames` on every call — including PATCHes that
   * only touch performers.
   */
  readonly entities: readonly ProjectEventEntity[];
  /** Starting parameter index ($N) the caller is using for this statement. */
  readonly startIndex: number;
}

export interface SearchBlobUpdatePlan {
  /** Full projected blob (caller can pass to embedding recompute). */
  readonly nextBlob: SearchBlob;
  /** SQL expression for the assignment, e.g. `search_blob = jsonb_set(...)`. */
  readonly sqlFragment: string;
  /** Positional parameter values to append to the UPDATE's binding array. */
  readonly params: unknown[];
  /** The `$N` index the next SET clause should start at. */
  readonly nextIndex: number;
  /** Whether any patches were produced (useful to branch on). */
  readonly hasPatches: boolean;
}

/**
 * Build the `search_blob = jsonb_set(jsonb_set(..., k1, v1), k2, v2, ...)`
 * fragment plus the new parameter list the caller should extend.
 *
 * Algorithm:
 *   1. Fold the current blob and the patch into a single
 *      `ProjectEventInput` shape. `partial` field names mirror the event
 *      row, which matches the projection input 1:1.
 *   2. Call `projectEventToBlob(merged, entities)` — the canonical
 *      projection shared with publish.
 *   3. Diff the resulting blob against the current blob key-by-key; emit
 *      one `jsonb_set` op per changed key. Always emit `full_text` so
 *      the generated `search_tsv` never lags.
 *
 * The SQL keeps the existing `COALESCE(search_blob, '{}'::jsonb)` +
 * chained `jsonb_set($path, ($val::text)::jsonb)` shape so any row that
 * arrives as SQL `NULL` still produces a well-formed jsonb object.
 */
export function buildSearchBlobUpdate(
  args: BuildSearchBlobUpdateArgs,
): SearchBlobUpdatePlan {
  const currentBlob = args.currentBlob ?? {};
  const merged = mergeStateFromPatch({
    currentBlob,
    partial: args.partial,
    currentPerformers: args.currentPerformers,
  });
  const target = projectEventToBlob(merged, args.entities);

  const changedKeys: ProjectedBlobKey[] = [];
  for (const key of PROJECTED_BLOB_KEYS) {
    if (!isTouchedKey(key, args.partial, currentBlob, target)) continue;
    changedKeys.push(key);
  }

  // Always re-emit full_text — the generated `search_tsv` column depends
  // on it, and the projection already rebuilt it inside `target`.
  const fullTextChanged =
    typeof target.full_text === "string" &&
    currentBlob.full_text !== target.full_text;

  if (changedKeys.length === 0 && !fullTextChanged) {
    return {
      nextBlob: target,
      sqlFragment: "",
      params: [],
      nextIndex: args.startIndex,
      hasPatches: false,
    };
  }

  let expr = "COALESCE(search_blob, '{}'::jsonb)";
  const params: unknown[] = [];
  let pidx = args.startIndex;

  const emit = (key: string, value: unknown): void => {
    expr = `jsonb_set(${expr}, $${pidx}, ($${pidx + 1}::text)::jsonb)`;
    params.push([key]); // Postgres text[] — single-key path.
    params.push(JSON.stringify(value ?? null));
    pidx += 2;
  };

  for (const key of changedKeys) {
    emit(key, target[key]);
  }
  if (fullTextChanged) {
    emit("full_text", target.full_text);
  }

  return {
    nextBlob: target,
    sqlFragment: `search_blob = ${expr}`,
    params,
    nextIndex: pidx,
    hasPatches: true,
  };
}

export { parseSearchBlob };

// ---------------------------------------------------------------------------
// Internal helpers
// ---------------------------------------------------------------------------

interface MergeStateArgs {
  readonly currentBlob: SearchBlob;
  readonly partial: Record<string, unknown>;
  readonly currentPerformers: readonly string[];
}

/**
 * Fold the patch body into a `ProjectEventInput` seeded from the current
 * blob. The blob already uses event-row field names for every projected
 * key, so the overlay is a straightforward property-by-property
 * assignment. `performers` is the lone exception — the blob does not
 * store it, so we seed from `currentPerformers` (the `events` row) and
 * let the patch override.
 */
function mergeStateFromPatch(args: MergeStateArgs): ProjectEventInput {
  const blob = args.currentBlob;
  const has = (k: string): boolean =>
    Object.prototype.hasOwnProperty.call(args.partial, k);

  const merged: ProjectEventInput = {
    // Scalars
    title: has("title")
      ? asStringOrEmpty(args.partial.title)
      : asStringOrEmpty(blob.title),
    description: has("description")
      ? asNullableString(args.partial.description)
      : asNullableString(blob.description ?? null),
    description_paragraphs: has("description_paragraphs")
      ? asStringArray(args.partial.description_paragraphs)
      : asStringArray(blob.description_paragraphs),
    venue_name: has("venue_name")
      ? asStringOrEmpty(args.partial.venue_name)
      : asStringOrEmpty(blob.venue_name),
    venue_city: has("venue_city")
      ? asNullableString(args.partial.venue_city)
      : asNullableString(blob.venue_city ?? null),
    venue_maps_url: has("venue_maps_url")
      ? asNullableString(args.partial.venue_maps_url)
      : asNullableString(blob.venue_maps_url ?? null),
    event_type: has("event_type")
      ? asNullableString(args.partial.event_type)
      : asNullableString(blob.event_type ?? null),
    lineup_text: has("lineup_text")
      ? asNullableString(args.partial.lineup_text)
      : asNullableString(blob.lineup_text ?? null),
    ticketing_url: has("ticketing_url")
      ? asNullableString(args.partial.ticketing_url)
      : asNullableString(blob.ticketing_url ?? null),
    // Lists
    performers: has("performers")
      ? asStringArray(args.partial.performers)
      : [...args.currentPerformers],
    tags: has("tags") ? asStringArray(args.partial.tags) : asStringArray(blob.tags),
    // Structured pass-throughs
    pricing: has("pricing")
      ? asRecordOrNull(args.partial.pricing)
      : asRecordOrNull(blob.pricing ?? null),
    embed_urls: has("embed_urls")
      ? asRecordArray(args.partial.embed_urls)
      : asRecordArray(blob.embed_urls),
    event_datetime_ranges: has("event_datetime_ranges")
      ? asRecordArray(args.partial.event_datetime_ranges)
      : asRecordArray(blob.event_datetime_ranges),
    // Datetime scalars — `build()` re-derives event_datetime from the
    // first event_datetimes entry when the scalar is missing, so we
    // only seed from the blob when the patch didn't override either.
    event_datetime: has("event_datetime")
      ? asDatetime(args.partial.event_datetime)
      : asDatetime(blob.event_datetime ?? null),
    event_datetimes: has("event_datetimes")
      ? asDatetimeArray(args.partial.event_datetimes)
      : asDatetimeArray(blob.event_datetimes),
    // Flags
    is_cancelled: has("is_cancelled")
      ? Boolean(args.partial.is_cancelled)
      : Boolean(blob.is_cancelled),
    is_sold_out: has("is_sold_out")
      ? Boolean(args.partial.is_sold_out)
      : Boolean(blob.is_sold_out),
    is_postponed: has("is_postponed")
      ? Boolean(args.partial.is_postponed)
      : Boolean(blob.is_postponed),
  };

  return merged;
}

function isTouchedKey(
  key: ProjectedBlobKey,
  partial: Record<string, unknown>,
  currentBlob: SearchBlob,
  target: SearchBlob,
): boolean {
  // A key is "touched" if the patch references it directly, the
  // projection changed it (e.g. performers edit → artists/participants
  // rebuild), or the underlying range/list edit cascades into it
  // (event_datetime_ranges change → event_datetime(s) rebuild).
  if (Object.prototype.hasOwnProperty.call(partial, key)) return true;
  if (key === "artists" || key === "participants") {
    return Object.prototype.hasOwnProperty.call(partial, "performers");
  }
  if (key === "event_datetime" || key === "event_datetimes") {
    return (
      Object.prototype.hasOwnProperty.call(partial, "event_datetime_ranges") ||
      Object.prototype.hasOwnProperty.call(partial, "event_datetimes") ||
      Object.prototype.hasOwnProperty.call(partial, "event_datetime")
    );
  }
  // Fall back to a stable JSON diff in case a list / record target
  // changed shape (e.g. projection normalization stripped an empty
  // string). This is defensive; primary trigger is the partial check
  // above.
  return !jsonEqual(currentBlob[key], target[key]);
}

function asStringOrEmpty(v: unknown): string {
  return typeof v === "string" ? v : "";
}

function asNullableString(v: unknown): string | null {
  if (v === null || v === undefined) return null;
  return typeof v === "string" ? v : null;
}

function asStringArray(v: unknown): string[] {
  if (!Array.isArray(v)) return [];
  const out: string[] = [];
  for (const item of v) {
    if (typeof item === "string") out.push(item);
  }
  return out;
}

function asRecordOrNull(v: unknown): Record<string, unknown> | null {
  if (v === null || v === undefined) return null;
  if (typeof v !== "object" || Array.isArray(v)) return null;
  return v as Record<string, unknown>;
}

function asRecordArray(v: unknown): Record<string, unknown>[] {
  if (!Array.isArray(v)) return [];
  const out: Record<string, unknown>[] = [];
  for (const item of v) {
    if (item !== null && typeof item === "object" && !Array.isArray(item)) {
      out.push(item as Record<string, unknown>);
    }
  }
  return out;
}

function asDatetime(v: unknown): Date | string | null {
  if (v === null || v === undefined) return null;
  if (v instanceof Date) return v;
  return typeof v === "string" ? v : null;
}

function asDatetimeArray(v: unknown): (Date | string)[] {
  if (!Array.isArray(v)) return [];
  const out: (Date | string)[] = [];
  for (const item of v) {
    if (item instanceof Date) out.push(item);
    else if (typeof item === "string") out.push(item);
  }
  return out;
}

function jsonEqual(a: unknown, b: unknown): boolean {
  try {
    return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
  } catch {
    return a === b;
  }
}
