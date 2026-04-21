/**
 * Canonical event → search_blob projection.
 *
 * This module is the **single** source of truth for how a
 * `posters.search_blob` row is derived from an event's structured state.
 * Both the publish path (fresh insert) and the edit PATCH path (partial
 * update) must funnel through `projectEventToBlob` so the two write
 * surfaces cannot drift.
 *
 * WP-01: prior to this extraction the edit path derived ops from a
 * hand-rolled scalar-key mapping that omitted `lineup_text`,
 * `description_paragraphs`, and the `performers → artists|participants`
 * rebuild. Any PATCH to those fields silently left the blob stale,
 * corrupting `rebuildFullText` and the generated `search_tsv`.
 *
 * Contract:
 *   - `projectEventToBlob(state, entities)` returns a `SearchBlob` that
 *     is byte-equivalent to `build(...)` on publish for the same final
 *     event + entity state.
 *   - `artists` and `participants` are always re-derived from
 *     `performers ∪ entityNames` (dedup-preserving the given order).
 *   - No I/O — pure function; caller is responsible for fetching the
 *     merged state (current blob + patch) and the entity-name list.
 */

import { build, type BuildSearchBlobInput, type SearchBlob } from "./pure";

/**
 * The merged event state the projection consumes. Shape mirrors
 * `BuildSearchBlobInput` — the edit path builds this by folding the
 * existing blob and the PATCH body into one record before calling
 * the projection.
 *
 * Extra unknown keys are accepted (and ignored) so callers can pass the
 * full current blob without stripping fields.
 */
export type ProjectEventInput = BuildSearchBlobInput;

/**
 * Minimal entity shape consumed by the projection. Only `name` is used
 * for `artists`/`participants`; `entity_type` is tracked for caller
 * ergonomics (callers reading from `entities` table already have both).
 */
export interface ProjectEventEntity {
  readonly name: string;
  readonly entity_type: string;
}

/**
 * Project a merged event state + entity list into a full `search_blob`.
 *
 * The resulting blob is byte-equivalent (by key-set and scalar value)
 * to what the publish path would produce for the same final state —
 * that is the invariant the edit-path regression test guards.
 */
export function projectEventToBlob(
  state: ProjectEventInput,
  entities: readonly ProjectEventEntity[] = [],
): SearchBlob {
  // Delegate to `build()` — it already owns the canonical projection
  // (empty-string coercion, dedup ordering, Date↔ISO, flag Boolean
  // coercion, full_text regeneration). Wrapping it behind this named
  // export pins the contract so the publish and edit paths both depend
  // on one export instead of the lower-level builder.
  return build({
    ...state,
    entities: entities.map((e) => ({
      name: e.name,
      entity_type: e.entity_type,
    })),
  });
}
