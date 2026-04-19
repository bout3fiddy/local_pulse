/**
 * Event datetime coercion for the edit PATCH path. Thin re-export wrapper
 * around the pure helper so route-layer callers have a named import with
 * edit semantics.
 *
 * Keeping it in its own file matches the WP-09 decomposition plan — the
 * helper is separately unit-testable and can grow additional edit-only
 * coercion without bloating `services/shared/search-blob/pure.ts`.
 */

export { coerceEventDatetimes } from "../shared/search-blob/pure";
