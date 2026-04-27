/**
 * Event datetime coercion for the edit PATCH path. Thin re-export wrapper
 * around the pure helper so route-layer callers have a named import with
 * edit semantics, and so edit-only coercion can grow here without bloating
 * `services/shared/search-blob/pure.ts`.
 */

export { coerceEventDatetimes } from "../shared/search-blob/pure";
